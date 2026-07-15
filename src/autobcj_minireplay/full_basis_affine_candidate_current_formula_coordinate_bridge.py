"""Post-audit symbolic bridge from ``current_formula`` to FullBasis coordinates.

The bridge is deliberately split by a hard target gate.  :func:`freeze_pretarget`
first verifies the FullBasis, production solve, Q[D_s] lift, sealed validation,
particular-support and canonical-candidate commitments.  Only a verified
``PreTargetFreeze`` can be passed to :func:`open_current_formula_target`, which
imports the formula-shaped target lazily.

The actual coordinate adapter is symbolic over ``Q[D_s]``.  It expands every
Lorentz contraction into the frozen ``L/A/B/C/E``, ``Y`` and ``s`` normal-form
monomials and then performs an exact dictionary lookup in the 10,724-column
FullBasis interface.  No cut value, amplitude sample, interpolation point,
prime choice, pivot choice or gauge choice participates in the embedding.

This is a representative-equivalence audit only.  It does not certify the
generic Stage-S layer, an integrated amplitude, or completeness of the old
72-column formula-shaped ansatz.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
from typing import Any, Iterable, Mapping, Sequence

import yaml

from .artifact_dag import (
    canonical_json_hash,
    make_artifact,
    read_artifact,
    verify_artifact,
    write_artifact,
)


ROOT = Path(__file__).resolve().parents[2]

FULL_BASIS_BUNDLE_SHA256 = (
    "d58589b746e3031133c04391ec583612385c17a89cceec02d1d532089ba38954"
)
FULL_BASIS_INTERFACE_SHA256 = (
    "86b3adc508284aa4cba5d47868d6663f0fbdb18666824bc0a88d7a9f5e18372b"
)
FULL_BASIS_CERTIFICATE_SHA256 = (
    "3cc2bdd9ee314675c9eb06f50b98cee83a5a263e7b30ec9ba1964cb9718ef8a0"
)
PRODUCTION_BATCH_SHA256 = (
    "7dc3490963dbb92a35c8ac67572b3a11783ccb4e79e5aa814cd18da38871a98a"
)
QLIFT_MANIFEST_SHA256 = (
    "cd7734387060b8423ed6092970ab90e0f8289b05ddfe4e71290af70951f12f3e"
)
QLIFT_CLEAN_SHA256 = (
    "a5c627449f5a8c9367eff41302b746fed3ba2d7c845354c8885116e2410f38ab"
)
SEALED_MANIFEST_SHA256 = (
    "95a638884c667f88f2ac27e17426b928b328abbcf9ea8239b0d4a4bd38167f7f"
)
SEALED_CLEAN_SHA256 = (
    "898c3314f52348071ebac637ed7687ea8731e76d95334a77878a66d42b75e76f"
)
PARTICULAR_PROMOTION_SHA256 = (
    "17c1014d0a17b959217d4e259a7485b10c8f51c8c2017e9454d9cb2d9fe969fa"
)
PARTICULAR_PROMOTION_CLEAN_SHA256 = (
    "3b8321ab3fe4f0983eac879547b8755f15b571672143ee8134d7fdf4e711830f"
)
CANONICAL_RATIONAL_CANDIDATE_SHA256 = (
    "511b71a13d268f504de8d9c5ac923cb47d30071e2ca44178af183fc27730a81a"
)

FULL_BASIS_BUNDLE_PATH = ROOT / "artifacts/full_basis_quotient_bundle.json"
FULL_BASIS_INTERFACE_PATH = (
    ROOT / "artifacts/full-basis-quotient/dag/basis_interface.json"
)
FULL_BASIS_CERTIFICATE_PATH = ROOT / (
    "artifacts/full-basis-quotient/certificates/FullBasisQuotientCertificate.json"
)
PRODUCTION_CAS = ROOT / (
    "artifacts/layered-full-numerator/reconstruction-production-v1/runner-cas"
)
QLIFT_CAS = ROOT / (
    "artifacts/layered-full-numerator/reconstruction-production-v1/qds-affine-cas"
)
SEALED_CAS = ROOT / (
    "artifacts/layered-full-numerator/reconstruction-production-v1/"
    "sealed-validation-cas"
)
PARTICULAR_CAS = ROOT / "artifacts/full-basis-affine-particular-support-promotion"
CURRENT_FORMULA_SOLVE_PATH = (
    ROOT / "artifacts/current-formula/solve/current_formula_coefficients.json"
)

CURRENT_FORMULA_SOLVE_SHA256 = (
    "4ff8b4f08fb3368160d059e6103f93dbad3be3df0bb7ee7831a2e8fe6ecc659e"
)
CURRENT_FORMULA_COEFFICIENT_SHA256 = (
    "53c7db35554a99cfac0ecd40961800156a0bc220b0bb3e6a75bcc0ad9e60792f"
)
CURRENT_FORMULA_SOURCE_PATH = ROOT / "src/autobcj_minireplay/current_formula.py"
CURRENT_FORMULA_SOURCE_SHA256 = (
    "7a3fd2c66ba268979f92604deba813673e6fbe327b7ee3bca3e63b9e15326715"
)

DEFAULT_SPEC_PATH = ROOT / (
    "specs/full_basis_affine_candidate_current_formula_coordinate_bridge_5pt.yaml"
)
CLI_PATH = ROOT / (
    "scripts/build_full_basis_affine_candidate_current_formula_coordinate_bridge.py"
)
DEFAULT_FORMAL_ARTIFACT_ROOT = ROOT / (
    "artifacts/full-basis-affine-candidate-current-formula-coordinate-bridge"
)

PRETARGET_FREEZE_TYPE = "FullBasisAffineCandidateCurrentFormulaPreTargetFreeze"
KNOWN_VECTOR_TYPE = "FullBasisAffineCandidateCurrentFormulaKnownVector10724"
PROJECTION_TYPE = "FullBasisAffineCandidateCurrentFormulaProjection1127"
KERNEL_COORDINATES_TYPE = (
    "FullBasisAffineCandidateCurrentFormulaKernelCoordinates207"
)
CERTIFICATE_TYPE = "FullBasisAffineCandidateCurrentFormulaCoordinateBridgeCertificate"
CLEAN_REPLAY_TYPE = "FullBasisAffineCandidateCurrentFormulaCoordinateBridgeCleanReplay"
FORMAL_ARTIFACT_TYPES = (
    PRETARGET_FREEZE_TYPE,
    KNOWN_VECTOR_TYPE,
    PROJECTION_TYPE,
    KERNEL_COORDINATES_TYPE,
    CERTIFICATE_TYPE,
)


class CoordinateBridgeError(ValueError):
    """Raised when a frozen binding or an exact coordinate identity fails."""


@dataclass(frozen=True, order=True, slots=True)
class AffineQ:
    """One coefficient ``intercept + D_spin*slope`` over the rationals."""

    intercept: Fraction = Fraction(0)
    slope: Fraction = Fraction(0)

    @classmethod
    def constant(cls, value: int | Fraction) -> "AffineQ":
        return cls(Fraction(value), Fraction(0))

    def __add__(self, other: "AffineQ") -> "AffineQ":
        return AffineQ(self.intercept + other.intercept, self.slope + other.slope)

    def __neg__(self) -> "AffineQ":
        return AffineQ(-self.intercept, -self.slope)

    def __sub__(self, other: "AffineQ") -> "AffineQ":
        return self + (-other)

    def __mul__(self, other: "AffineQ") -> "AffineQ":
        if self.slope and other.slope:
            raise CoordinateBridgeError("symbolic expression exceeded Q[D_spin] degree one")
        return AffineQ(
            self.intercept * other.intercept,
            self.intercept * other.slope + self.slope * other.intercept,
        )

    def scale(self, value: int | Fraction) -> "AffineQ":
        factor = Fraction(value)
        return AffineQ(self.intercept * factor, self.slope * factor)

    @property
    def is_zero(self) -> bool:
        return not self.intercept and not self.slope

    def payload(self) -> list[list[int]]:
        return [
            [self.intercept.numerator, self.intercept.denominator],
            [self.slope.numerator, self.slope.denominator],
        ]


ZERO_AFFINE = AffineQ()
STATE_COUNT = AffineQ(Fraction(-2), Fraction(1))


@dataclass(frozen=True, order=True, slots=True)
class Monomial:
    """One canonical FullBasis image monomial."""

    polarization: tuple[str, ...] = ()
    Y_exponents: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)
    s_exponents: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)

    def __post_init__(self) -> None:
        if len(self.Y_exponents) != 5 or len(self.s_exponents) != 5:
            raise CoordinateBridgeError("FullBasis monomials require five Y and five s powers")
        if any(power < 0 for power in (*self.Y_exponents, *self.s_exponents)):
            raise CoordinateBridgeError("FullBasis monomial powers must be nonnegative")
        canonical = _canonical_factors(self.polarization)
        if self.polarization != canonical:
            raise CoordinateBridgeError("polarization factors are not in canonical order")

    def multiply(self, other: "Monomial") -> "Monomial":
        return Monomial(
            polarization=_canonical_factors((*self.polarization, *other.polarization)),
            Y_exponents=tuple(
                left + right
                for left, right in zip(self.Y_exponents, other.Y_exponents)
            ),  # type: ignore[arg-type]
            s_exponents=tuple(
                left + right
                for left, right in zip(self.s_exponents, other.s_exponents)
            ),  # type: ignore[arg-type]
        )

    def image_key(self) -> tuple[Any, ...]:
        return self.polarization, self.Y_exponents, self.s_exponents


def _factor_sort_key(factor: str) -> tuple[int, int, int, str]:
    if len(factor) == 3 and factor.startswith("E") and factor[1:].isdigit():
        return 0, int(factor[1]) - 1, int(factor[2]) - 1, factor
    if len(factor) >= 2 and factor[0] in "LABC" and factor[1:].isdigit():
        return 1, int(factor[1:]) - 1, "LABC".index(factor[0]), factor
    raise CoordinateBridgeError(f"unknown FullBasis polarization factor {factor!r}")


def _canonical_factors(factors: Iterable[str]) -> tuple[str, ...]:
    return tuple(sorted(factors, key=_factor_sort_key))


@dataclass(frozen=True, slots=True)
class SparsePolynomial:
    """Small immutable sparse polynomial in the canonical FullBasis ring."""

    terms: tuple[tuple[Monomial, AffineQ], ...] = ()

    def __post_init__(self) -> None:
        previous: Monomial | None = None
        for monomial, coefficient in self.terms:
            if coefficient.is_zero:
                raise CoordinateBridgeError("sparse polynomials may not store zero terms")
            if previous is not None and monomial <= previous:
                raise CoordinateBridgeError("sparse polynomial terms are not strictly ordered")
            previous = monomial

    @classmethod
    def from_terms(
        cls, terms: Mapping[Monomial, AffineQ] | Iterable[tuple[Monomial, AffineQ]]
    ) -> "SparsePolynomial":
        source = terms.items() if isinstance(terms, Mapping) else terms
        combined: dict[Monomial, AffineQ] = {}
        for monomial, coefficient in source:
            value = combined.get(monomial, ZERO_AFFINE) + coefficient
            if value.is_zero:
                combined.pop(monomial, None)
            else:
                combined[monomial] = value
        return cls(tuple(sorted(combined.items())))

    @classmethod
    def constant(cls, value: int | Fraction | AffineQ) -> "SparsePolynomial":
        coefficient = value if isinstance(value, AffineQ) else AffineQ.constant(value)
        if coefficient.is_zero:
            return cls()
        return cls(((Monomial(), coefficient),))

    def __add__(self, other: "SparsePolynomial") -> "SparsePolynomial":
        return SparsePolynomial.from_terms((*self.terms, *other.terms))

    def __neg__(self) -> "SparsePolynomial":
        return self.scale(-1)

    def __sub__(self, other: "SparsePolynomial") -> "SparsePolynomial":
        return self + (-other)

    def __mul__(self, other: "SparsePolynomial") -> "SparsePolynomial":
        if not self.terms or not other.terms:
            return SparsePolynomial()
        return SparsePolynomial.from_terms(
            (
                left_monomial.multiply(right_monomial),
                left_coefficient * right_coefficient,
            )
            for left_monomial, left_coefficient in self.terms
            for right_monomial, right_coefficient in other.terms
        )

    def scale(self, value: int | Fraction | AffineQ) -> "SparsePolynomial":
        coefficient = value if isinstance(value, AffineQ) else AffineQ.constant(value)
        if coefficient.is_zero:
            return SparsePolynomial()
        return SparsePolynomial.from_terms(
            (monomial, term_coefficient * coefficient)
            for monomial, term_coefficient in self.terms
        )

    @property
    def term_count(self) -> int:
        return len(self.terms)


def _product(values: Iterable[SparsePolynomial]) -> SparsePolynomial:
    result = SparsePolynomial.constant(1)
    for value in values:
        result = result * value
    return result


def _single_factor(name: str) -> SparsePolynomial:
    monomial = Monomial(polarization=_canonical_factors((name,)))
    return SparsePolynomial(((monomial, AffineQ.constant(1)),))


def _Y(index: int) -> SparsePolynomial:
    powers = tuple(1 if position == index else 0 for position in range(5))
    return SparsePolynomial(
        ((Monomial(Y_exponents=powers), AffineQ.constant(1)),)  # type: ignore[arg-type]
    )


def _s(index: int) -> SparsePolynomial:
    powers = tuple(1 if position == index else 0 for position in range(5))
    return SparsePolynomial(
        ((Monomial(s_exponents=powers), AffineQ.constant(1)),)  # type: ignore[arg-type]
    )


def _k_dot_k(left: int, right: int) -> SparsePolynomial:
    left %= 5
    right %= 5
    if left == right:
        return SparsePolynomial()
    separation = (right - left) % 5
    if separation == 1:
        return _s(left).scale(Fraction(1, 2))
    if separation == 4:
        return _s(right).scale(Fraction(1, 2))
    if separation == 2:
        return (
            _s((left + 3) % 5) - _s(left) - _s((left + 1) % 5)
        ).scale(Fraction(1, 2))
    # k_left.k_right = k_right.k_left, with left three steps before right.
    return _k_dot_k(right, left)


def _k_dot_epsilon(momentum: int, epsilon: int) -> SparsePolynomial:
    momentum %= 5
    epsilon %= 5
    delta = (momentum - epsilon) % 5
    leg = epsilon + 1
    if delta == 0:
        return SparsePolynomial()
    A = _single_factor(f"A{leg}")
    B = _single_factor(f"B{leg}")
    C = _single_factor(f"C{leg}")
    if delta == 1:
        return (A + C).scale(Fraction(1, 2))
    if delta == 2:
        return (B - C).scale(Fraction(1, 2))
    if delta == 3:
        return (-B - C).scale(Fraction(1, 2))
    return (C - A).scale(Fraction(1, 2))


def _epsilon_dot_epsilon(left: int, right: int) -> SparsePolynomial:
    left %= 5
    right %= 5
    if left == right:
        raise CoordinateBridgeError("epsilon_i.epsilon_i is outside the declared ring")
    left, right = sorted((left, right))
    return _single_factor(f"E{left + 1}{right + 1}")


def _route_dot_epsilon(route: int, epsilon: int) -> SparsePolynomial:
    """Return ``ell_route.epsilon_epsilon`` in the frozen rooted routing."""

    route %= 5
    epsilon %= 5
    result = _single_factor(f"L{epsilon + 1}")
    if route > epsilon:
        for momentum in range(epsilon, route):
            result = result + _k_dot_epsilon(momentum, epsilon)
    elif route < epsilon:
        for momentum in range(route, epsilon):
            result = result - _k_dot_epsilon(momentum, epsilon)
    return result


VectorAtom = tuple[str, int]


def _vector_dot(left: VectorAtom, right: VectorAtom) -> SparsePolynomial:
    left_kind, left_leg = left
    right_kind, right_leg = right
    if left_kind == right_kind == "k":
        return _k_dot_k(left_leg, right_leg)
    if left_kind == "k" and right_kind == "e":
        return _k_dot_epsilon(left_leg, right_leg)
    if left_kind == "e" and right_kind == "k":
        return _k_dot_epsilon(right_leg, left_leg)
    if left_kind == right_kind == "e":
        return _epsilon_dot_epsilon(left_leg, right_leg)
    raise CoordinateBridgeError("unknown dyad vector atom")


def _trace_f_word(legs: Sequence[int]) -> SparsePolynomial:
    """Expand ``Tr(f_i1 ... f_in)`` as a cyclic dyad chain."""

    legs = tuple(int(leg) % 5 for leg in legs)
    if not legs or len(legs) == 1:
        return SparsePolynomial()
    total = SparsePolynomial()
    for choices in product((0, 1), repeat=len(legs)):
        left_atoms: list[VectorAtom] = []
        right_atoms: list[VectorAtom] = []
        sign = 1
        for leg, choice in zip(legs, choices):
            if choice == 0:
                left_atoms.append(("k", leg))
                right_atoms.append(("e", leg))
            else:
                left_atoms.append(("e", leg))
                right_atoms.append(("k", leg))
                sign = -sign
        chain = _product(
            _vector_dot(right_atoms[index], left_atoms[(index + 1) % len(legs)])
            for index in range(len(legs))
        )
        total = total + chain.scale(sign)
    return total


def _C_word(legs: Sequence[int]) -> SparsePolynomial:
    """Expand ``Tr(prod_i(f_i-(ell_i.e_i)1))`` over ``Q[D_spin]``."""

    legs = tuple(int(leg) % 5 for leg in legs)
    total = SparsePolynomial()
    for mask in range(1 << len(legs)):
        field_legs = tuple(
            leg for position, leg in enumerate(legs) if (mask >> position) & 1
        )
        scalar_legs = tuple(
            leg for position, leg in enumerate(legs) if not ((mask >> position) & 1)
        )
        scalar = _product(
            _single_factor(f"L{leg + 1}").scale(-1) for leg in scalar_legs
        )
        if not field_legs:
            trace = SparsePolynomial.constant(STATE_COUNT)
        else:
            trace = _trace_f_word(field_legs)
        total = total + trace * scalar
    return total


@dataclass(frozen=True, slots=True)
class RationalQCandidate:
    intercept: tuple[Fraction, ...]
    slope: tuple[Fraction, ...]
    kernel: tuple[tuple[Fraction, ...], ...]
    pivots: tuple[int, ...]
    free_coordinates: tuple[int, ...]
    rational_vector_sha256s: tuple[str, ...]
    dense_vector_sha256s: tuple[str, ...]
    dense_family_sha256: str
    candidate_sha256: str


@dataclass(frozen=True, slots=True)
class PreTargetFreeze:
    """Immutable capability proving that all answer-blind inputs were frozen."""

    commitments: tuple[tuple[str, str], ...]
    production_candidate_sha256s: tuple[str, ...]
    q_candidate: RationalQCandidate
    current_formula_source_sha256: str
    freeze_sha256: str


@dataclass(frozen=True, slots=True)
class CurrentFormulaTarget:
    column_names: tuple[str, ...]
    q_column_names: tuple[str, ...]
    q_monomials: tuple[tuple[int, int, int], ...]
    coefficients: tuple[tuple[str, Fraction], ...]
    basis_definitions_sha256: str
    solve_artifact_sha256: str
    coefficient_sha256: str
    current_formula_source_sha256: str
    pretarget_freeze_sha256: str


def _artifact_path(root: Path, artifact_type: str, content_hash: str) -> Path:
    return root / artifact_type / f"{content_hash}.json"


def _dense_q_vector(payload: Mapping[str, Any]) -> tuple[Fraction, ...]:
    if payload.get("coordinate_count") != 1127:
        raise CoordinateBridgeError("Q-lift vector coordinate count changed")
    dense = [Fraction(0) for _ in range(1127)]
    previous = -1
    for entry in payload.get("sparse_entries", ()):
        index = entry.get("coordinate_index")
        numerator = entry.get("numerator")
        denominator = entry.get("denominator")
        if (
            type(index) is not int
            or not previous < index < 1127
            or type(numerator) is not int
            or numerator == 0
            or type(denominator) is not int
            or denominator <= 0
        ):
            raise CoordinateBridgeError("malformed Q-lift sparse rational entry")
        dense[index] = Fraction(numerator, denominator)
        previous = index
    dense_payload = [[value.numerator, value.denominator] for value in dense]
    if canonical_json_hash(dense_payload) != payload.get("dense_rational_vector_sha256"):
        raise CoordinateBridgeError("Q-lift dense vector commitment changed")
    return tuple(dense)


def _freeze_payload(
    commitments: Sequence[tuple[str, str]],
    candidate_hashes: Sequence[str],
    q_candidate: RationalQCandidate,
    current_formula_source_sha256: str,
) -> dict[str, Any]:
    return {
        "schema": "autobcj.full-basis-current-formula-pretarget-freeze.v1",
        "commitments": [list(record) for record in commitments],
        "production_candidate_sha256s": list(candidate_hashes),
        "q_candidate": {
            "candidate_sha256": q_candidate.candidate_sha256,
            "dense_family_sha256": q_candidate.dense_family_sha256,
            "rational_vector_sha256s": list(q_candidate.rational_vector_sha256s),
            "dense_vector_sha256s": list(q_candidate.dense_vector_sha256s),
            "pivots_sha256": canonical_json_hash(list(q_candidate.pivots)),
            "free_coordinates_sha256": canonical_json_hash(
                list(q_candidate.free_coordinates)
            ),
        },
        "postfreeze_target_source_pins": {
            "current_formula.py": current_formula_source_sha256,
        },
        "target_opened": False,
        "known_formula_basis_gauge_prime_or_pivot_consumed": False,
    }


def _assert_freeze(freeze: PreTargetFreeze) -> None:
    expected = canonical_json_hash(
        _freeze_payload(
            freeze.commitments,
            freeze.production_candidate_sha256s,
            freeze.q_candidate,
            freeze.current_formula_source_sha256,
        )
    )
    if expected != freeze.freeze_sha256:
        raise CoordinateBridgeError("pretarget freeze capability was altered")
    if freeze.q_candidate.candidate_sha256 != CANONICAL_RATIONAL_CANDIDATE_SHA256:
        raise CoordinateBridgeError("pretarget canonical rational candidate changed")


def freeze_pretarget(
    *,
    expected_current_formula_source_sha256: str = CURRENT_FORMULA_SOURCE_SHA256,
) -> PreTargetFreeze:
    """Verify every answer-blind dependency and return an immutable freeze.

    This function intentionally contains no import of ``current_formula`` and
    no path under ``artifacts/current-formula``.
    """

    if "autobcj_minireplay.current_formula" in sys.modules:
        raise CoordinateBridgeError(
            "current_formula is already loaded; pretarget freeze requires a fresh interpreter"
        )
    if (
        len(expected_current_formula_source_sha256) != 64
        or expected_current_formula_source_sha256.lower()
        != expected_current_formula_source_sha256
        or any(
            character not in "0123456789abcdef"
            for character in expected_current_formula_source_sha256
        )
    ):
        raise CoordinateBridgeError("postfreeze current_formula source pin is malformed")

    fixed_artifacts = (
        ("full_basis_bundle", FULL_BASIS_BUNDLE_PATH, FULL_BASIS_BUNDLE_SHA256),
        (
            "full_basis_interface",
            FULL_BASIS_INTERFACE_PATH,
            FULL_BASIS_INTERFACE_SHA256,
        ),
        (
            "full_basis_certificate",
            FULL_BASIS_CERTIFICATE_PATH,
            FULL_BASIS_CERTIFICATE_SHA256,
        ),
        (
            "production_batch",
            _artifact_path(
                PRODUCTION_CAS,
                "LayeredReconstructionBatchManifest",
                PRODUCTION_BATCH_SHA256,
            ),
            PRODUCTION_BATCH_SHA256,
        ),
        (
            "qlift_manifest",
            _artifact_path(QLIFT_CAS, "LayeredQDsAffineLiftManifest", QLIFT_MANIFEST_SHA256),
            QLIFT_MANIFEST_SHA256,
        ),
        (
            "qlift_clean",
            _artifact_path(QLIFT_CAS, "LayeredQDsAffineLiftCleanReplay", QLIFT_CLEAN_SHA256),
            QLIFT_CLEAN_SHA256,
        ),
        (
            "sealed_manifest",
            _artifact_path(
                SEALED_CAS,
                "LayeredSealedValidationBatchManifest",
                SEALED_MANIFEST_SHA256,
            ),
            SEALED_MANIFEST_SHA256,
        ),
        (
            "sealed_clean",
            _artifact_path(
                SEALED_CAS,
                "LayeredSealedValidationCleanReplay",
                SEALED_CLEAN_SHA256,
            ),
            SEALED_CLEAN_SHA256,
        ),
        (
            "particular_promotion",
            _artifact_path(
                PARTICULAR_CAS,
                "FullBasisAffineParticularSupportPromotion",
                PARTICULAR_PROMOTION_SHA256,
            ),
            PARTICULAR_PROMOTION_SHA256,
        ),
        (
            "particular_promotion_clean",
            _artifact_path(
                PARTICULAR_CAS,
                "FullBasisAffineParticularSupportPromotionCleanReplay",
                PARTICULAR_PROMOTION_CLEAN_SHA256,
            ),
            PARTICULAR_PROMOTION_CLEAN_SHA256,
        ),
    )
    loaded = {
        name: read_artifact(path, expected_content_hash=expected)
        for name, path, expected in fixed_artifacts
    }
    commitments = tuple((name, expected) for name, _, expected in fixed_artifacts)

    interface = loaded["full_basis_interface"]["payload"]
    projection = interface.get("symmetry_restricted_projection", {})
    if (
        len(interface.get("basis_columns", ())) != 10724
        or projection.get("active_coordinate_count") != 1127
        or projection.get("forced_zero_orbit_count") != 53
        or projection.get("not_an_invertible_coordinate_map_for_arbitrary_full_vectors")
        is not True
    ):
        raise CoordinateBridgeError("FullBasis coordinate interface changed")

    qpayload = loaded["qlift_manifest"]["payload"]
    spayload = loaded["sealed_manifest"]["payload"]
    ppayload = loaded["particular_promotion"]["payload"]
    candidate_hashes = tuple(qpayload["parallel_live_closure"]["candidate_sha256s"])
    if (
        len(candidate_hashes) != 12
        or tuple(spayload.get("candidate_upstream_sha256s", ())) != candidate_hashes
        or spayload.get("Q_lift_manifest_sha256") != QLIFT_MANIFEST_SHA256
        or spayload.get("canonical_rational_candidate_sha256")
        != CANONICAL_RATIONAL_CANDIDATE_SHA256
        or ppayload.get("affine_vector_sha256s")
        != [
            qpayload["rational_reconstruction"]["affine_intercept_vector_sha256"],
            qpayload["rational_reconstruction"]["affine_slope_vector_sha256"],
        ]
    ):
        raise CoordinateBridgeError("solve/Q-lift/sealed/particular lineage changed")

    for content_hash in candidate_hashes:
        read_artifact(
            _artifact_path(
                PRODUCTION_CAS,
                "LayeredReconstructionModularAffineCandidate",
                content_hash,
            ),
            expected_content_hash=content_hash,
        )

    rational = qpayload["rational_reconstruction"]
    vector_hashes = (
        rational["affine_intercept_vector_sha256"],
        rational["affine_slope_vector_sha256"],
        *rational["canonical_kernel_vector_sha256s"],
    )
    if len(vector_hashes) != 209:
        raise CoordinateBridgeError("Q-lift rational vector family changed")
    dense_vectors: list[tuple[Fraction, ...]] = []
    dense_hashes: list[str] = []
    for content_hash in vector_hashes:
        artifact = read_artifact(
            _artifact_path(
                QLIFT_CAS, "LayeredQDsAffineSparseRationalVector", content_hash
            ),
            expected_content_hash=content_hash,
        )
        dense = _dense_q_vector(artifact["payload"])
        dense_vectors.append(dense)
        dense_hashes.append(artifact["payload"]["dense_rational_vector_sha256"])

    gauge = qpayload["canonical_affine_gauge"]
    pivots = tuple(gauge["pivots"])
    free = tuple(gauge["free_coordinates"])
    if len(pivots) != 920 or len(free) != 207:
        raise CoordinateBridgeError("Q-lift rank/nullity changed")
    intercept, slope, *kernel = dense_vectors
    if any(intercept[index] or slope[index] for index in free):
        raise CoordinateBridgeError("Q-lift particular is no longer free-zero")
    for row, vector in enumerate(kernel):
        if any(
            vector[free[column]] != (Fraction(1) if row == column else Fraction(0))
            for column in range(207)
        ):
            raise CoordinateBridgeError("Q-lift kernel free submatrix is not identity")

    dense_family_sha256 = canonical_json_hash(dense_hashes)
    science = {
        "Q_lift_manifest_sha256": QLIFT_MANIFEST_SHA256,
        "Q_lift_clean_replay_sha256": QLIFT_CLEAN_SHA256,
        "production_batch_manifest_sha256": PRODUCTION_BATCH_SHA256,
        "rational_vector_sha256s": list(vector_hashes),
        "dense_rational_vector_sha256s": dense_hashes,
        "dense_family_sha256": dense_family_sha256,
        "pivots_sha256": canonical_json_hash(list(pivots)),
        "free_coordinates_sha256": canonical_json_hash(list(free)),
    }
    candidate_sha256 = canonical_json_hash(science)
    if candidate_sha256 != CANONICAL_RATIONAL_CANDIDATE_SHA256:
        raise CoordinateBridgeError("canonical rational candidate hash changed")
    q_candidate = RationalQCandidate(
        intercept=intercept,
        slope=slope,
        kernel=tuple(kernel),
        pivots=pivots,
        free_coordinates=free,
        rational_vector_sha256s=tuple(vector_hashes),
        dense_vector_sha256s=tuple(dense_hashes),
        dense_family_sha256=dense_family_sha256,
        candidate_sha256=candidate_sha256,
    )
    freeze_sha256 = canonical_json_hash(
        _freeze_payload(
            commitments,
            candidate_hashes,
            q_candidate,
            expected_current_formula_source_sha256,
        )
    )
    return PreTargetFreeze(
        commitments=commitments,
        production_candidate_sha256s=candidate_hashes,
        q_candidate=q_candidate,
        current_formula_source_sha256=expected_current_formula_source_sha256,
        freeze_sha256=freeze_sha256,
    )


def _fraction_from_record(record: Mapping[str, Any]) -> Fraction:
    if "numerator" in record and "denominator" in record:
        return Fraction(record["numerator"], record["denominator"])
    value = record.get("value")
    if isinstance(value, Mapping):
        return Fraction(value["numerator"], value["denominator"])
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return Fraction(value[0], value[1])
    raise CoordinateBridgeError("unknown current-formula coefficient encoding")


def open_current_formula_target(freeze: PreTargetFreeze) -> CurrentFormulaTarget:
    """Lazy-open the old 72-column target after the pretarget freeze exists."""

    _assert_freeze(freeze)
    if "autobcj_minireplay.current_formula" in sys.modules:
        raise CoordinateBridgeError(
            "current_formula was loaded outside the postfreeze target gate"
        )
    if (
        sha256(CURRENT_FORMULA_SOURCE_PATH.read_bytes()).hexdigest()
        != freeze.current_formula_source_sha256
    ):
        raise CoordinateBridgeError("current_formula source changed after pretarget freeze")
    # The import is intentionally local and occurs after the capability check.
    from . import current_formula as target_module

    artifact = read_artifact(
        CURRENT_FORMULA_SOLVE_PATH,
        expected_content_hash=CURRENT_FORMULA_SOLVE_SHA256,
    )
    payload = artifact["payload"]
    records = payload.get("coefficients")
    if not isinstance(records, list):
        raise CoordinateBridgeError("current-formula coefficient records changed")
    coefficients = tuple(
        (record["name"], _fraction_from_record(record)) for record in records
    )
    names = tuple(target_module.CURRENT_FORMULA_COLUMN_NAMES)
    if (
        tuple(name for name, _ in coefficients) != names
        or len(names) != 72
        or payload.get("coefficient_hash") != CURRENT_FORMULA_COEFFICIENT_SHA256
    ):
        raise CoordinateBridgeError("current-formula target order/hash changed")
    return CurrentFormulaTarget(
        column_names=names,
        q_column_names=tuple(target_module.Q_COLUMN_NAMES),
        q_monomials=tuple(target_module.PHYSICAL_Q_MONOMIALS),
        coefficients=coefficients,
        basis_definitions_sha256=canonical_json_hash(
            target_module.CURRENT_FORMULA_BASIS_DEFINITIONS
        ),
        solve_artifact_sha256=CURRENT_FORMULA_SOLVE_SHA256,
        coefficient_sha256=CURRENT_FORMULA_COEFFICIENT_SHA256,
        current_formula_source_sha256=freeze.current_formula_source_sha256,
        pretarget_freeze_sha256=freeze.freeze_sha256,
    )


def transcribe_current_formula_columns(
    freeze: PreTargetFreeze, target: CurrentFormulaTarget
) -> dict[str, SparsePolynomial]:
    """Symbolically expand all 72 target columns in the rooted FullBasis ring."""

    _assert_freeze(freeze)
    if target.pretarget_freeze_sha256 != freeze.freeze_sha256:
        raise CoordinateBridgeError("target was not opened from this pretarget freeze")
    values = {name: SparsePolynomial() for name in target.column_names}
    required = {
        "B1_C12345",
        "B4_C123_contact",
        "B6_F12_q45e3_contact",
        "B6_F23_q45e1_contact",
        "B6_F13_q45e2_contact",
        "B4_C1_double_contact",
        "B5_K3e1_double_contact",
        "B5_K5e1_double_contact",
    }
    if not required.issubset(values) or len(target.q_column_names) != 64:
        raise CoordinateBridgeError("current-formula column families changed")

    values["B1_C12345"] = _C_word((0, 1, 2, 3, 4))
    for shift in range(5):
        leg = tuple((shift + position) % 5 for position in range(5))
        e23 = _epsilon_dot_epsilon(leg[1], leg[2])
        e45 = _epsilon_dot_epsilon(leg[3], leg[4])
        y3 = _Y(leg[2])
        y5 = _Y(leg[4])
        single_contact = e45 * y5
        double_contact = e23 * e45 * y3 * y5

        values["B4_C123_contact"] = values["B4_C123_contact"] + (
            _C_word(leg[:3]) * single_contact
        )
        f_primitives = (
            (
                "B6_F12_q45e3_contact",
                _trace_f_word((leg[0], leg[1])),
                leg[2],
            ),
            (
                "B6_F23_q45e1_contact",
                _trace_f_word((leg[1], leg[2])),
                leg[0],
            ),
            (
                "B6_F13_q45e2_contact",
                _trace_f_word((leg[0], leg[2])),
                leg[1],
            ),
        )
        for name, trace, epsilon in f_primitives:
            q_dot = (
                _k_dot_epsilon(leg[4], epsilon)
                - _k_dot_epsilon(leg[3], epsilon)
            ).scale(Fraction(1, 2))
            values[name] = values[name] + trace * q_dot * single_contact

        for routes, name in zip(target.q_monomials, target.q_column_names):
            a, b, c = routes
            primitive = (
                _route_dot_epsilon(leg[a - 1], leg[0])
                * _route_dot_epsilon(leg[b - 1], leg[1])
                * _route_dot_epsilon(leg[c - 1], leg[2])
                * single_contact
            ).scale(STATE_COUNT)
            values[name] = values[name] + primitive

        values["B4_C1_double_contact"] = values[
            "B4_C1_double_contact"
        ] + _C_word((leg[0],)) * double_contact
        values["B5_K3e1_double_contact"] = values[
            "B5_K3e1_double_contact"
        ] + (_k_dot_epsilon(leg[2], leg[0]) * double_contact).scale(STATE_COUNT)
        values["B5_K5e1_double_contact"] = values[
            "B5_K5e1_double_contact"
        ] + (_k_dot_epsilon(leg[4], leg[0]) * double_contact).scale(STATE_COUNT)

    if tuple(values) != target.column_names or any(not value.terms for value in values.values()):
        raise CoordinateBridgeError("symbolic transcription lost a target column")
    return values


def _basis_image_map(freeze: PreTargetFreeze) -> tuple[dict[tuple[Any, ...], int], dict[str, Any]]:
    _assert_freeze(freeze)
    artifact = read_artifact(
        FULL_BASIS_INTERFACE_PATH, expected_content_hash=FULL_BASIS_INTERFACE_SHA256
    )
    payload = artifact["payload"]
    result: dict[tuple[Any, ...], int] = {}
    for column in payload["basis_columns"]:
        image = column["canonical_image_monomial"]
        key = (
            tuple(image["polarization"]),
            tuple(image["Y_exponents"]),
            tuple(image["s_exponents"]),
        )
        if key in result:
            raise CoordinateBridgeError("FullBasis canonical image key is not unique")
        result[key] = column["basis_index"]
    if len(result) != 10724:
        raise CoordinateBridgeError("FullBasis canonical image dictionary changed")
    return result, payload


def embed_formula_columns(
    freeze: PreTargetFreeze,
    columns: Mapping[str, SparsePolynomial],
) -> tuple[dict[str, dict[int, AffineQ]], dict[str, Any]]:
    """Embed symbolic columns into the 10,724-dimensional quotient exactly."""

    image_map, _ = _basis_image_map(freeze)
    embedded: dict[str, dict[int, AffineQ]] = {}
    missing: list[dict[str, Any]] = []
    term_count = 0
    for name, polynomial in columns.items():
        vector: dict[int, AffineQ] = {}
        for monomial, coefficient in polynomial.terms:
            term_count += 1
            index = image_map.get(monomial.image_key())
            if index is None:
                missing.append(
                    {
                        "column": name,
                        "polarization": list(monomial.polarization),
                        "Y_exponents": list(monomial.Y_exponents),
                        "s_exponents": list(monomial.s_exponents),
                        "coefficient": coefficient.payload(),
                    }
                )
                continue
            value = vector.get(index, ZERO_AFFINE) + coefficient
            if value.is_zero:
                vector.pop(index, None)
            else:
                vector[index] = value
        embedded[name] = dict(sorted(vector.items()))
    coverage = {
        "formula_column_count": len(columns),
        "symbolic_term_count": term_count,
        "covered_term_count": term_count - len(missing),
        "missing_term_count": len(missing),
        "missing_terms_sha256": canonical_json_hash(missing),
        "basis_coordinate_union_count": len(
            {index for vector in embedded.values() for index in vector}
        ),
    }
    return embedded, coverage


def _rational_rank(vectors: Sequence[Mapping[int, Fraction]]) -> int:
    echelon: dict[int, dict[int, Fraction]] = {}
    for source in vectors:
        vector = {index: value for index, value in source.items() if value}
        while vector:
            pivot = min(vector)
            if pivot not in echelon:
                scale = vector[pivot]
                echelon[pivot] = {
                    index: value / scale for index, value in vector.items()
                }
                break
            factor = vector[pivot]
            row = echelon[pivot]
            for index, value in row.items():
                updated = vector.get(index, Fraction(0)) - factor * value
                if updated:
                    vector[index] = updated
                else:
                    vector.pop(index, None)
    return len(echelon)


def formula_embedding_rank(embedded: Mapping[str, Mapping[int, AffineQ]]) -> int:
    """Rank the 72 columns over Q after stacking intercept and slope blocks."""

    vectors = []
    for vector in embedded.values():
        stacked: dict[int, Fraction] = {}
        for index, value in vector.items():
            if value.intercept:
                stacked[index] = value.intercept
            if value.slope:
                stacked[10724 + index] = value.slope
        vectors.append(stacked)
    return _rational_rank(vectors)


def evaluate_symbolic_polynomial(
    polynomial: SparsePolynomial,
    coordinates: Mapping[str, Any],
    *,
    D_spin: int,
) -> int:
    """Evaluate one symbolic polynomial at an exact finite-field holdout.

    This helper is not used to build coordinates.  It exists only for an
    independent post-transcription comparison with the direct tensor formula.
    """

    prime = coordinates.get("prime")
    if type(prime) is not int or prime <= 2 or type(D_spin) is not int:
        raise CoordinateBridgeError("an odd prime and integer D_spin are required")
    Y = coordinates.get("Y")
    s = coordinates.get("s")
    factors = coordinates.get("polarization_factors")
    if (
        not isinstance(Y, Sequence)
        or len(Y) != 5
        or not isinstance(s, Sequence)
        or len(s) != 5
        or not isinstance(factors, Mapping)
    ):
        raise CoordinateBridgeError("malformed FullBasis evaluation coordinates")
    total = 0
    for monomial, coefficient in polynomial.terms:
        rational = coefficient.intercept + D_spin * coefficient.slope
        value = rational.numerator * pow(rational.denominator, -1, prime) % prime
        for factor in monomial.polarization:
            value = value * int(factors[factor]) % prime
        for scalar, exponent in zip(Y, monomial.Y_exponents):
            value = value * pow(int(scalar), exponent, prime) % prime
        for scalar, exponent in zip(s, monomial.s_exponents):
            value = value * pow(int(scalar), exponent, prime) % prime
        total = (total + value) % prime
    return total


def contract_target(
    target: CurrentFormulaTarget,
    embedded: Mapping[str, Mapping[int, AffineQ]],
) -> dict[int, AffineQ]:
    """Contract the exact 72-column embedding with the frozen target coefficients."""

    if tuple(embedded) != target.column_names:
        raise CoordinateBridgeError("embedded target column order changed")
    result: dict[int, AffineQ] = {}
    for name, coefficient in target.coefficients:
        for index, value in embedded[name].items():
            updated = result.get(index, ZERO_AFFINE) + value.scale(coefficient)
            if updated.is_zero:
                result.pop(index, None)
            else:
                result[index] = updated
    return dict(sorted(result.items()))


def project_required_D5_character(
    freeze: PreTargetFreeze, full_vector: Mapping[int, AffineQ]
) -> tuple[tuple[AffineQ, ...], dict[str, Any]]:
    """Extract the 1127 active orbit coordinates after exact D5 checks."""

    _, interface = _basis_image_map(freeze)
    projection = interface["symmetry_restricted_projection"]
    coordinates: list[AffineQ] = []
    checked_members = 0
    mismatches: list[dict[str, Any]] = []
    for coordinate_index, orbit in enumerate(
        projection["active_required_character_orbit_expansions"]
    ):
        expansion = orbit["expansion"]
        first = expansion[0]
        expected = full_vector.get(first["basis_index"], ZERO_AFFINE).scale(
            Fraction(1, first["coefficient"])
        )
        for member in expansion:
            checked_members += 1
            observed = full_vector.get(member["basis_index"], ZERO_AFFINE)
            required = expected.scale(member["coefficient"])
            if observed != required:
                mismatches.append(
                    {
                        "coordinate_index": coordinate_index,
                        "basis_index": member["basis_index"],
                        "observed": observed.payload(),
                        "required": required.payload(),
                    }
                )
        coordinates.append(expected)
    forced_nonzero = []
    for orbit in projection["symmetry_forced_zero_orbits"]:
        for index in orbit["member_basis_indices"]:
            checked_members += 1
            value = full_vector.get(index, ZERO_AFFINE)
            if not value.is_zero:
                forced_nonzero.append({"basis_index": index, "value": value.payload()})
    if mismatches or forced_nonzero or checked_members != 10724:
        raise CoordinateBridgeError(
            "current-formula target does not lie in the frozen required D5 character"
        )
    audit = {
        "active_coordinate_count": len(coordinates),
        "checked_full_basis_member_count": checked_members,
        "active_orbit_mismatch_count": len(mismatches),
        "forced_zero_nonzero_count": len(forced_nonzero),
        "projection_used_only_after_full_vector_D5_verification": True,
    }
    return tuple(coordinates), audit


def solve_kernel_coordinates(
    freeze: PreTargetFreeze, known: Sequence[AffineQ]
) -> dict[str, Any]:
    """Solve ``known = particular + K*alpha`` in intercept and slope blocks."""

    _assert_freeze(freeze)
    candidate = freeze.q_candidate
    if len(known) != 1127:
        raise CoordinateBridgeError("known representative needs 1127 orbit coordinates")
    delta_intercept = tuple(
        value.intercept - particular
        for value, particular in zip(known, candidate.intercept)
    )
    delta_slope = tuple(
        value.slope - particular
        for value, particular in zip(known, candidate.slope)
    )
    alpha_intercept = tuple(delta_intercept[index] for index in candidate.free_coordinates)
    alpha_slope = tuple(delta_slope[index] for index in candidate.free_coordinates)

    residual_intercept = []
    residual_slope = []
    for coordinate in range(1127):
        reconstructed_intercept = candidate.intercept[coordinate] + sum(
            alpha * vector[coordinate]
            for alpha, vector in zip(alpha_intercept, candidate.kernel)
        )
        reconstructed_slope = candidate.slope[coordinate] + sum(
            alpha * vector[coordinate]
            for alpha, vector in zip(alpha_slope, candidate.kernel)
        )
        if reconstructed_intercept != known[coordinate].intercept:
            residual_intercept.append(coordinate)
        if reconstructed_slope != known[coordinate].slope:
            residual_slope.append(coordinate)
    if residual_intercept or residual_slope:
        raise CoordinateBridgeError(
            "current-formula representative is outside the frozen affine candidate family"
        )
    alpha_payload = {
        "intercept": [
            [value.numerator, value.denominator] for value in alpha_intercept
        ],
        "slope": [[value.numerator, value.denominator] for value in alpha_slope],
    }
    return {
        "kernel_dimension": 207,
        "intercept_alpha": alpha_intercept,
        "slope_alpha": alpha_slope,
        "intercept_nonzero_count": sum(bool(value) for value in alpha_intercept),
        "slope_nonzero_count": sum(bool(value) for value in alpha_slope),
        "alpha_sha256": canonical_json_hash(alpha_payload),
        "intercept_residual_count": len(residual_intercept),
        "slope_residual_count": len(residual_slope),
        "intercept_coordinate_check_count": 1127,
        "slope_coordinate_check_count": 1127,
        "free_coordinate_identity_used_after_target_open": True,
        "target_did_not_select_basis_gauge_pivots_free_coordinates_or_prime": True,
    }


def affine_vector_sha256(
    vector: Mapping[int, AffineQ] | Sequence[AffineQ], *, coordinate_count: int
) -> str:
    """Commit one sparse affine vector in an explicit ambient dimension."""

    if isinstance(vector, Mapping):
        source = sorted(vector.items())
    else:
        if len(vector) != coordinate_count:
            raise CoordinateBridgeError("dense affine vector dimension changed")
        source = enumerate(vector)
    entries = [
        {
            "coordinate_index": index,
            "intercept": [value.intercept.numerator, value.intercept.denominator],
            "slope": [value.slope.numerator, value.slope.denominator],
        }
        for index, value in source
        if not value.is_zero
    ]
    if any(not 0 <= entry["coordinate_index"] < coordinate_count for entry in entries):
        raise CoordinateBridgeError("sparse affine coordinate lies outside its ambient space")
    return canonical_json_hash(
        {"coordinate_count": coordinate_count, "sparse_entries": entries}
    )


def bridge_stage_spec_scientific_hash(spec: Mapping[str, Any]) -> str:
    """Hash scientific configuration, excluding implementation/execution pins."""

    scientific = json.loads(json.dumps(dict(spec)))
    scientific.pop("implementation", None)
    scientific.pop("formal_CAS", None)
    return canonical_json_hash(scientific)


def _raw_sha256(path: Path) -> str:
    try:
        return sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise CoordinateBridgeError(f"cannot hash source {path}: {exc}") from exc


def load_bridge_stage_spec(
    path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise CoordinateBridgeError(f"cannot load coordinate bridge StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise CoordinateBridgeError("coordinate bridge StageSpec must be an object")
    spec = json.loads(json.dumps(dict(parsed)))
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id")
        != "5pt-full-basis-affine-candidate-current-formula-coordinate-bridge-v1"
        or spec.get("status")
        != "KNOWN_REPRESENTATIVE_IN_FROZEN_AFFINE_FAMILY_VERIFIED"
    ):
        raise CoordinateBridgeError("coordinate bridge StageSpec identity changed")
    implementation = spec.get("implementation")
    if not isinstance(implementation, Mapping):
        raise CoordinateBridgeError("coordinate bridge implementation pins are missing")
    expected_sources = {
        "module": Path(__file__).resolve(),
        "cli": CLI_PATH,
        "artifact_dag": ROOT / "src/autobcj_minireplay/artifact_dag.py",
        "test": ROOT
        / "tests/test_full_basis_affine_candidate_current_formula_coordinate_bridge.py",
    }
    for name, source in expected_sources.items():
        path_key = f"{name}_path"
        hash_key = f"{name}_raw_sha256"
        if (
            implementation.get(path_key) != str(source.relative_to(ROOT))
            or implementation.get(hash_key) != _raw_sha256(source)
        ):
            raise CoordinateBridgeError(f"coordinate bridge source pin {name} changed")
    if (
        implementation.get("current_formula_path")
        != str(CURRENT_FORMULA_SOURCE_PATH.relative_to(ROOT))
        or implementation.get("current_formula_raw_sha256")
        != CURRENT_FORMULA_SOURCE_SHA256
    ):
        raise CoordinateBridgeError("current_formula source constant/spec pin disagree")
    formal = spec.get("formal_CAS")
    if not isinstance(formal, Mapping) or formal.get("authorized_to_write_formal_CAS") not in (
        True,
        False,
    ):
        raise CoordinateBridgeError("formal CAS authorization schema changed")
    target = spec.get("lazy_target")
    if (
        not isinstance(target, Mapping)
        or target.get("current_formula_solve_sha256") != CURRENT_FORMULA_SOLVE_SHA256
        or target.get("current_formula_coefficient_sha256")
        != CURRENT_FORMULA_COEFFICIENT_SHA256
        or target.get("current_formula_source_raw_sha256")
        != CURRENT_FORMULA_SOURCE_SHA256
    ):
        raise CoordinateBridgeError("lazy current-formula target pins changed")
    return spec


def _is_under_tmp(path: Path) -> bool:
    resolved = path.resolve()
    return resolved == Path("/tmp") or Path("/tmp") in resolved.parents


def _authorize_artifact_root(
    root: Path, spec: Mapping[str, Any], *, authorize_formal_cas: bool
) -> Path:
    resolved = root.resolve()
    if _is_under_tmp(resolved):
        return resolved
    if not authorize_formal_cas:
        raise CoordinateBridgeError(
            "non-/tmp coordinate CAS requires explicit --authorize-formal-cas"
        )
    if spec["formal_CAS"]["authorized_to_write_formal_CAS"] is not True:
        raise CoordinateBridgeError(
            "StageSpec does not authorize formal coordinate CAS writes"
        )
    return resolved


def _pretty_artifact_bytes(artifact: Mapping[str, Any]) -> bytes:
    verify_artifact(artifact)
    return (
        json.dumps(
            dict(artifact),
            ensure_ascii=False,
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


class CoordinateBridgeCAS:
    """Create-once content-addressed store used by the formal builder."""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def path(self, artifact_type: str, content_hash: str) -> Path:
        return self.root / artifact_type / f"{content_hash}.json"

    def read(self, artifact_type: str, content_hash: str) -> dict[str, Any]:
        artifact = read_artifact(
            self.path(artifact_type, content_hash),
            expected_content_hash=content_hash,
        )
        if artifact["artifact_type"] != artifact_type:
            raise CoordinateBridgeError("coordinate CAS artifact type changed")
        return artifact

    def store(self, artifact: Mapping[str, Any]) -> Path:
        content_hash = verify_artifact(artifact)
        path = self.path(str(artifact["artifact_type"]), content_hash)
        expected_bytes = _pretty_artifact_bytes(artifact)
        if path.exists():
            stored = self.read(str(artifact["artifact_type"]), content_hash)
            if stored != dict(artifact) or path.read_bytes() != expected_bytes:
                raise CoordinateBridgeError("immutable coordinate CAS object differs")
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        write_artifact(path, artifact)
        if path.read_bytes() != expected_bytes:
            raise CoordinateBridgeError("coordinate CAS serializer changed")
        return path


def _affine_records(
    vector: Mapping[int, AffineQ] | Sequence[AffineQ], *, coordinate_count: int
) -> list[dict[str, int]]:
    if isinstance(vector, Mapping):
        source = sorted(vector.items())
    else:
        if len(vector) != coordinate_count:
            raise CoordinateBridgeError("affine record vector dimension changed")
        source = enumerate(vector)
    records = [
        {
            "coordinate_index": index,
            "intercept_numerator": value.intercept.numerator,
            "intercept_denominator": value.intercept.denominator,
            "slope_numerator": value.slope.numerator,
            "slope_denominator": value.slope.denominator,
        }
        for index, value in source
        if not value.is_zero
    ]
    if any(not 0 <= record["coordinate_index"] < coordinate_count for record in records):
        raise CoordinateBridgeError("affine record coordinate outside ambient dimension")
    return records


def _make_pretarget_artifact(
    freeze: PreTargetFreeze, *, spec_hash: str
) -> dict[str, Any]:
    payload = {
        **_freeze_payload(
            freeze.commitments,
            freeze.production_candidate_sha256s,
            freeze.q_candidate,
            freeze.current_formula_source_sha256,
        ),
        "pretarget_freeze_sha256": freeze.freeze_sha256,
        "status": "PRETARGET_DEPENDENCIES_FROZEN_CURRENT_FORMULA_UNOPENED",
        "current_formula_absent_from_sys_modules_at_freeze": True,
        "pretarget_artifact_must_be_stored_before_target_gate": True,
    }
    return make_artifact(
        artifact_type=PRETARGET_FREEZE_TYPE,
        spec_hash=spec_hash,
        payload=payload,
        upstream_hashes=[
            *(value for _, value in freeze.commitments),
            *freeze.production_candidate_sha256s,
            *freeze.q_candidate.rational_vector_sha256s,
        ],
    )


def _make_posttarget_artifacts(
    freeze: PreTargetFreeze,
    target: CurrentFormulaTarget,
    *,
    spec_hash: str,
    pretarget_artifact: Mapping[str, Any],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    polynomials = transcribe_current_formula_columns(freeze, target)
    embedded, coverage = embed_formula_columns(freeze, polynomials)
    rank = formula_embedding_rank(embedded)
    full_target = contract_target(target, embedded)
    orbit_target, symmetry = project_required_D5_character(freeze, full_target)
    solution = solve_kernel_coordinates(freeze, orbit_target)

    full_records = _affine_records(full_target, coordinate_count=10724)
    known = make_artifact(
        artifact_type=KNOWN_VECTOR_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "status": "KNOWN_FORMULA_SYMBOLICALLY_EMBEDDED_IN_FULL_BASIS",
            "coordinate_count": 10724,
            "nonzero_record_count": len(full_records),
            "intercept_nonzero_count": sum(
                bool(value.intercept) for value in full_target.values()
            ),
            "slope_nonzero_count": sum(
                bool(value.slope) for value in full_target.values()
            ),
            "record_format": [
                "coordinate_index",
                "intercept_numerator",
                "intercept_denominator",
                "slope_numerator",
                "slope_denominator",
            ],
            "records": full_records,
            "records_sha256": canonical_json_hash(full_records),
            "affine_vector_sha256": affine_vector_sha256(
                full_target, coordinate_count=10724
            ),
            "formula_column_count": 72,
            "formula_embedding_rank": rank,
            "coverage": coverage,
            "current_formula_solve_sha256": target.solve_artifact_sha256,
            "current_formula_coefficient_sha256": target.coefficient_sha256,
            "current_formula_source_sha256": target.current_formula_source_sha256,
            "finite_amplitude_or_cut_points_used": False,
        },
        upstream_hashes=[
            pretarget_artifact["content_hash"],
            target.solve_artifact_sha256,
            FULL_BASIS_INTERFACE_SHA256,
        ],
    )

    orbit_records = _affine_records(orbit_target, coordinate_count=1127)
    projection = make_artifact(
        artifact_type=PROJECTION_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "status": "KNOWN_FULL_VECTOR_IN_REQUIRED_D5_CHARACTER",
            "coordinate_count": 1127,
            "nonzero_record_count": len(orbit_records),
            "records": orbit_records,
            "records_sha256": canonical_json_hash(orbit_records),
            "affine_vector_sha256": affine_vector_sha256(
                orbit_target, coordinate_count=1127
            ),
            "symmetry_projection": symmetry,
            "live_D5_member_check_count": 10724,
            "negative_stabilizer_orbit_count": 53,
            "forced_zero_nonzero_count": 0,
        },
        upstream_hashes=[known["content_hash"], FULL_BASIS_INTERFACE_SHA256],
    )

    alpha_records = [
        {
            "kernel_index": index,
            "free_coordinate_index": freeze.q_candidate.free_coordinates[index],
            "intercept_numerator": intercept.numerator,
            "intercept_denominator": intercept.denominator,
            "slope_numerator": slope.numerator,
            "slope_denominator": slope.denominator,
        }
        for index, (intercept, slope) in enumerate(
            zip(solution["intercept_alpha"], solution["slope_alpha"])
        )
        if intercept or slope
    ]
    kernel = make_artifact(
        artifact_type=KERNEL_COORDINATES_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "status": "KNOWN_REPRESENTATIVE_AFFINE_KERNEL_COORDINATES_SOLVED",
            "kernel_dimension": 207,
            "sparse_record_count": len(alpha_records),
            "records": alpha_records,
            "records_sha256": canonical_json_hash(alpha_records),
            "alpha_sha256": solution["alpha_sha256"],
            "intercept_nonzero_count": solution["intercept_nonzero_count"],
            "slope_nonzero_count": solution["slope_nonzero_count"],
            "intercept_coordinate_check_count": solution[
                "intercept_coordinate_check_count"
            ],
            "slope_coordinate_check_count": solution["slope_coordinate_check_count"],
            "intercept_residual_count": solution["intercept_residual_count"],
            "slope_residual_count": solution["slope_residual_count"],
            "free_coordinate_identity_used_after_target_open": True,
            "target_did_not_select_basis_gauge_pivots_free_coordinates_or_prime": True,
        },
        upstream_hashes=[
            projection["content_hash"],
            QLIFT_MANIFEST_SHA256,
            freeze.q_candidate.candidate_sha256,
        ],
    )

    artifacts = {
        PRETARGET_FREEZE_TYPE: dict(pretarget_artifact),
        KNOWN_VECTOR_TYPE: known,
        PROJECTION_TYPE: projection,
        KERNEL_COORDINATES_TYPE: kernel,
    }
    certificate_payload = {
        "schema_version": 1,
        "status": "KNOWN_REPRESENTATIVE_IN_FROZEN_AFFINE_FAMILY_VERIFIED",
        "pretarget_freeze_artifact_sha256": pretarget_artifact["content_hash"],
        "known_vector_10724_sha256": known["content_hash"],
        "projection_1127_sha256": projection["content_hash"],
        "kernel_coordinates_207_sha256": kernel["content_hash"],
        "known_affine_vector_sha256": known["payload"]["affine_vector_sha256"],
        "projected_affine_vector_sha256": projection["payload"][
            "affine_vector_sha256"
        ],
        "alpha_sha256": solution["alpha_sha256"],
        "symbolic_term_count": coverage["symbolic_term_count"],
        "missing_symbolic_term_count": coverage["missing_term_count"],
        "duplicate_full_basis_image_key_count": 0,
        "formula_embedding_rank": rank,
        "live_D5_member_check_count": 10724,
        "active_orbit_mismatch_count": symmetry["active_orbit_mismatch_count"],
        "forced_zero_nonzero_count": symmetry["forced_zero_nonzero_count"],
        "live_intercept_coordinate_check_count": solution[
            "intercept_coordinate_check_count"
        ],
        "live_slope_coordinate_check_count": solution[
            "slope_coordinate_check_count"
        ],
        "intercept_residual_count": solution["intercept_residual_count"],
        "slope_residual_count": solution["slope_residual_count"],
        "claim_boundary": {
            "representative_equivalence_only": True,
            "generic_Stage_S_certified": False,
            "full_numerator_certified": False,
            "amplitude_or_integration_certified": False,
            "old_72_column_ansatz_completeness_claimed": False,
            "Kira_MI_or_BDK_target_opened": False,
        },
    }
    certificate = make_artifact(
        artifact_type=CERTIFICATE_TYPE,
        spec_hash=spec_hash,
        payload=certificate_payload,
        upstream_hashes=[
            artifact["content_hash"] for artifact in artifacts.values()
        ],
    )
    artifacts[CERTIFICATE_TYPE] = certificate
    science = {
        "coverage": coverage,
        "rank": rank,
        "full_target": full_target,
        "orbit_target": orbit_target,
        "symmetry": symmetry,
        "solution": solution,
    }
    return artifacts, science


def _stored_object_bytes(cas: CoordinateBridgeCAS, artifacts: Mapping[str, Mapping[str, Any]]) -> int:
    return sum(
        cas.path(artifact_type, artifact["content_hash"]).stat().st_size
        for artifact_type, artifact in artifacts.items()
    )


def build_coordinate_bridge_cas(
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    """Write five create-once objects; pretarget is physically stored first."""

    spec = load_bridge_stage_spec(spec_path)
    root = _authorize_artifact_root(
        Path(artifact_root), spec, authorize_formal_cas=authorize_formal_cas
    )
    spec_hash = bridge_stage_spec_scientific_hash(spec)
    freeze = freeze_pretarget(
        expected_current_formula_source_sha256=spec["lazy_target"][
            "current_formula_source_raw_sha256"
        ]
    )
    if freeze.freeze_sha256 != spec["strict_target_gate"]["pretarget_freeze_sha256"]:
        raise CoordinateBridgeError("pretarget freeze commitment changed")
    pretarget = _make_pretarget_artifact(freeze, spec_hash=spec_hash)
    cas = CoordinateBridgeCAS(root)
    pretarget_path = cas.store(pretarget)
    if not pretarget_path.is_file():
        raise CoordinateBridgeError("pretarget artifact was not stored before target gate")
    target = open_current_formula_target(freeze)
    artifacts, _ = _make_posttarget_artifacts(
        freeze,
        target,
        spec_hash=spec_hash,
        pretarget_artifact=pretarget,
    )
    for artifact_type in FORMAL_ARTIFACT_TYPES[1:]:
        cas.store(artifacts[artifact_type])
    hashes = [artifacts[artifact_type]["content_hash"] for artifact_type in FORMAL_ARTIFACT_TYPES]
    return {
        "ok": True,
        "status": "KNOWN_REPRESENTATIVE_IN_FROZEN_AFFINE_FAMILY_VERIFIED",
        "mode": "BUILD_FIVE_OBJECTS",
        "artifact_root": str(root),
        "stage_spec_scientific_sha256": spec_hash,
        "ordered_artifact_types": list(FORMAL_ARTIFACT_TYPES),
        "ordered_artifact_sha256s": hashes,
        "ordered_artifact_sha256s_sha256": canonical_json_hash(hashes),
        "certificate_sha256": artifacts[CERTIFICATE_TYPE]["content_hash"],
        "artifact_count": 5,
        "stored_bytes": _stored_object_bytes(cas, artifacts),
        "pretarget_stored_before_current_formula_import": True,
        "clean_replay_written": False,
    }


def replay_coordinate_bridge_cas(
    certificate_sha256: str,
    *,
    artifact_root: str | Path,
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    authorize_formal_cas: bool = False,
) -> dict[str, Any]:
    """Live-rebuild five objects byte-for-byte, then write terminal clean replay."""

    spec = load_bridge_stage_spec(spec_path)
    root = _authorize_artifact_root(
        Path(artifact_root), spec, authorize_formal_cas=authorize_formal_cas
    )
    spec_hash = bridge_stage_spec_scientific_hash(spec)
    cas = CoordinateBridgeCAS(root)
    freeze = freeze_pretarget(
        expected_current_formula_source_sha256=spec["lazy_target"][
            "current_formula_source_raw_sha256"
        ]
    )
    if freeze.freeze_sha256 != spec["strict_target_gate"]["pretarget_freeze_sha256"]:
        raise CoordinateBridgeError("pretarget freeze commitment changed")
    pretarget = _make_pretarget_artifact(freeze, spec_hash=spec_hash)
    stored_pretarget = cas.read(PRETARGET_FREEZE_TYPE, pretarget["content_hash"])
    if (
        stored_pretarget != pretarget
        or cas.path(PRETARGET_FREEZE_TYPE, pretarget["content_hash"]).read_bytes()
        != _pretty_artifact_bytes(pretarget)
    ):
        raise CoordinateBridgeError("stored pretarget differs before target replay gate")
    target = open_current_formula_target(freeze)
    artifacts, science = _make_posttarget_artifacts(
        freeze,
        target,
        spec_hash=spec_hash,
        pretarget_artifact=pretarget,
    )
    if artifacts[CERTIFICATE_TYPE]["content_hash"] != certificate_sha256:
        raise CoordinateBridgeError("registered coordinate certificate changed")
    for artifact_type in FORMAL_ARTIFACT_TYPES:
        expected = artifacts[artifact_type]
        stored = cas.read(artifact_type, expected["content_hash"])
        path = cas.path(artifact_type, expected["content_hash"])
        if stored != expected or path.read_bytes() != _pretty_artifact_bytes(expected):
            raise CoordinateBridgeError(
                f"stored {artifact_type} is not byte-identical to live rebuild"
            )
    five_hashes = [
        artifacts[artifact_type]["content_hash"] for artifact_type in FORMAL_ARTIFACT_TYPES
    ]
    clean = make_artifact(
        artifact_type=CLEAN_REPLAY_TYPE,
        spec_hash=spec_hash,
        payload={
            "schema_version": 1,
            "status": "KNOWN_REPRESENTATIVE_COORDINATE_BRIDGE_CLEAN_REPLAY",
            "certificate_sha256": certificate_sha256,
            "ordered_five_artifact_sha256s": five_hashes,
            "ordered_five_artifact_sha256s_sha256": canonical_json_hash(five_hashes),
            "all_five_stored_artifacts_byte_identical_to_live_rebuild": True,
            "live_D5_member_check_count": 10724,
            "active_orbit_mismatch_count": science["symmetry"][
                "active_orbit_mismatch_count"
            ],
            "negative_stabilizer_orbit_count": 53,
            "forced_zero_nonzero_count": science["symmetry"][
                "forced_zero_nonzero_count"
            ],
            "live_intercept_coordinate_check_count": science["solution"][
                "intercept_coordinate_check_count"
            ],
            "live_slope_coordinate_check_count": science["solution"][
                "slope_coordinate_check_count"
            ],
            "intercept_residual_count": science["solution"][
                "intercept_residual_count"
            ],
            "slope_residual_count": science["solution"]["slope_residual_count"],
            "current_formula_lazy_opened_only_after_stored_pretarget_reverified": True,
            "fresh_prime_holdout_participated_in_embedding_or_alpha": False,
            "formal_execution_fields_excluded_from_stage_spec_scientific_hash": True,
            "generic_Stage_S_certified": False,
            "full_numerator_amplitude_or_integration_certified": False,
        },
        upstream_hashes=five_hashes,
    )
    cas.store(clean)
    all_artifacts = {**artifacts, CLEAN_REPLAY_TYPE: clean}
    return {
        "ok": True,
        "status": clean["payload"]["status"],
        "mode": "STRICT_LIVE_REPLAY_AND_CLEAN",
        "artifact_root": str(root),
        "stage_spec_scientific_sha256": spec_hash,
        "certificate_sha256": certificate_sha256,
        "clean_replay_sha256": clean["content_hash"],
        "ordered_five_artifact_sha256s": five_hashes,
        "all_five_stored_artifacts_byte_identical_to_live_rebuild": True,
        "live_D5_member_check_count": 10724,
        "live_intercept_coordinate_check_count": 1127,
        "live_slope_coordinate_check_count": 1127,
        "intercept_residual_count": 0,
        "slope_residual_count": 0,
        "artifact_count": 6,
        "stored_bytes": _stored_object_bytes(cas, all_artifacts),
    }


def run_coordinate_audit() -> dict[str, Any]:
    """Run the complete post-freeze representative-equivalence audit."""

    freeze = freeze_pretarget()
    target = open_current_formula_target(freeze)
    polynomials = transcribe_current_formula_columns(freeze, target)
    embedded, coverage = embed_formula_columns(freeze, polynomials)
    rank = formula_embedding_rank(embedded)
    full_target = contract_target(target, embedded)
    orbit_target, symmetry = project_required_D5_character(freeze, full_target)
    solution = solve_kernel_coordinates(freeze, orbit_target)
    return {
        "status": "KNOWN_REPRESENTATIVE_IN_FROZEN_AFFINE_FAMILY_VERIFIED",
        "pretarget_freeze_sha256": freeze.freeze_sha256,
        "current_formula_solve_sha256": target.solve_artifact_sha256,
        "current_formula_coefficient_sha256": target.coefficient_sha256,
        "current_formula_basis_definitions_sha256": target.basis_definitions_sha256,
        "coverage": coverage,
        "formula_embedding_rank": rank,
        "target_full_basis_nonzero_count": len(full_target),
        "target_full_basis_vector_sha256": affine_vector_sha256(
            full_target, coordinate_count=10724
        ),
        "target_orbit_vector_sha256": affine_vector_sha256(
            orbit_target, coordinate_count=1127
        ),
        "symmetry_projection": symmetry,
        "kernel_solution": {
            key: value
            for key, value in solution.items()
            if key not in {"intercept_alpha", "slope_alpha"}
        },
        "claim_boundary": {
            "representative_equivalence_only": True,
            "finite_amplitude_or_cut_points_used": False,
            "generic_Stage_S_certified": False,
            "full_numerator_certified": False,
            "full_amplitude_or_integration_certified": False,
            "old_72_column_ansatz_completeness_claimed": False,
        },
    }


__all__ = [
    "AffineQ",
    "CoordinateBridgeError",
    "CurrentFormulaTarget",
    "Monomial",
    "PreTargetFreeze",
    "SparsePolynomial",
    "contract_target",
    "affine_vector_sha256",
    "bridge_stage_spec_scientific_hash",
    "build_coordinate_bridge_cas",
    "embed_formula_columns",
    "evaluate_symbolic_polynomial",
    "formula_embedding_rank",
    "freeze_pretarget",
    "load_bridge_stage_spec",
    "open_current_formula_target",
    "project_required_D5_character",
    "run_coordinate_audit",
    "replay_coordinate_bridge_cas",
    "solve_kernel_coordinates",
    "transcribe_current_formula_columns",
]
