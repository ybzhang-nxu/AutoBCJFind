"""Independent dimension profiles for finite-field five-point samples.

The legacy Stage-04I evaluator uses one ``FFOps.dimension`` for loop
momenta, polarization vectors, and spin traces.  This module deliberately
does *not* adapt that evaluator.  It defines the dimension contract needed
by the full reconstruction so later target and numerator backends can opt in
without silently identifying physically different dimensions.

``DimensionProfile`` describes integer, split-signature samples.  The
dimensionally continued FDH and HV amplitude profiles are represented
separately by symbolic substitution metadata; they are not valid integer
profiles.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from math import gcd
from types import MappingProxyType
from typing import Any, Iterable, Mapping, Sequence, TypeVar


Scalar = TypeVar("Scalar")
AuditValue = int | Fraction | tuple["AuditValue", ...]


def _require_integer(name: str, value: object) -> int:
    """Return ``value`` as an int while rejecting bools and coercions."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    return value


def _require_sample_dimension(name: str, value: object) -> int:
    """Validate a dimension supported by the split-signature FF backend."""
    dimension = _require_integer(name, value)
    if dimension < 4 or (dimension - 4) % 2:
        raise ValueError(f"{name} must be 4 plus a non-negative even number")
    return dimension


@dataclass(frozen=True)
class StateCountDecomposition:
    """Physical internal states in a vector-plus-adjoint-scalar split.

    A ``D_loop``-dimensional massless vector has ``D_loop - 2`` physical
    states.  Extending its spin space to ``D_spin`` supplies
    ``D_spin - D_loop`` adjoint-scalar states, giving ``D_spin - 2`` states
    in total.
    """

    D_loop: int
    D_spin: int
    vector_state_count: int
    adjoint_scalar_state_count: int
    total_state_count: int

    @classmethod
    def from_dimensions(cls, D_loop: int, D_spin: int) -> "StateCountDecomposition":
        D_loop = _require_sample_dimension("D_loop", D_loop)
        D_spin = _require_sample_dimension("D_spin", D_spin)
        if D_spin < D_loop:
            raise ValueError("D_spin must be greater than or equal to D_loop")
        vector_count = D_loop - 2
        scalar_count = D_spin - D_loop
        return cls(
            D_loop=D_loop,
            D_spin=D_spin,
            vector_state_count=vector_count,
            adjoint_scalar_state_count=scalar_count,
            total_state_count=vector_count + scalar_count,
        )

    def __post_init__(self) -> None:
        # Prevent hand-constructed instances from bypassing the invariant.
        D_loop = _require_sample_dimension("D_loop", self.D_loop)
        D_spin = _require_sample_dimension("D_spin", self.D_spin)
        if D_spin < D_loop:
            raise ValueError("D_spin must be greater than or equal to D_loop")
        for name in (
            "vector_state_count",
            "adjoint_scalar_state_count",
            "total_state_count",
        ):
            _require_integer(name, getattr(self, name))
        observed = (
            self.vector_state_count,
            self.adjoint_scalar_state_count,
            self.total_state_count,
        )
        required = (
            D_loop - 2,
            D_spin - D_loop,
            D_spin - 2,
        )
        if observed != required:
            raise ValueError(
                "state counts must equal (D_loop - 2, D_spin - D_loop, D_spin - 2)"
            )

    def recombine(
        self,
        vector_contribution: AuditValue,
        one_scalar_contribution: AuditValue,
        *,
        modulus: int | None = None,
    ) -> AuditValue:
        """Return ``R(D_loop) + (D_spin-D_loop) R_scalar`` exactly."""
        vector = _normalise_value(vector_contribution, modulus)
        scalar = _normalise_value(one_scalar_contribution, modulus)
        _require_same_shape(vector, scalar)
        return _value_add(
            vector,
            _value_scale(scalar, self.adjoint_scalar_state_count, modulus),
            modulus,
        )


@dataclass(frozen=True)
class DimensionProfile:
    """A validated exact-integer dimension sample for five-point replay.

    The five external momenta are kept in a four-dimensional subspace.  The
    external polarization, loop-momentum, and internal-spin spaces may be
    enlarged independently, subject to embeddability and the current
    split-signature backend's even-dimension requirement.
    """

    D_mom_ext: int
    D_pol_ext: int
    D_loop: int
    D_spin: int

    def __post_init__(self) -> None:
        for name in ("D_mom_ext", "D_pol_ext", "D_loop", "D_spin"):
            _require_sample_dimension(name, getattr(self, name))
        if self.D_mom_ext != 4:
            raise ValueError(
                "five-point integer samples keep external momenta in a four-dimensional subspace"
            )
        if self.D_pol_ext < self.D_mom_ext:
            raise ValueError("D_pol_ext must contain the external momentum space")
        if self.D_loop < self.D_mom_ext:
            raise ValueError("D_loop must contain the external momentum space")
        if self.D_spin < self.D_pol_ext:
            raise ValueError("D_spin must contain the external polarization space")
        if self.D_spin < self.D_loop:
            raise ValueError("D_spin must be greater than or equal to D_loop")

    @property
    def state_counts(self) -> StateCountDecomposition:
        return StateCountDecomposition.from_dimensions(self.D_loop, self.D_spin)

    @property
    def legacy_single_dimension_compatible(self) -> bool:
        """Whether the three non-momentum dimensions happen to coincide.

        ``True`` only describes shape compatibility with the legacy backend;
        it is not evidence that a state-sum implementation has been migrated.
        """
        return self.D_pol_ext == self.D_loop == self.D_spin

    def with_D_spin(self, D_spin: int) -> "DimensionProfile":
        """Return a profile with fixed kinematics and a new spin dimension."""
        return type(self)(
            D_mom_ext=self.D_mom_ext,
            D_pol_ext=self.D_pol_ext,
            D_loop=self.D_loop,
            D_spin=D_spin,
        )

    def embed_momentum_to_loop(self, vector: Sequence[Scalar]) -> tuple[Scalar | int, ...]:
        return embed_vector(
            vector,
            self.D_loop,
            source_dimension=self.D_mom_ext,
        )

    def embed_momentum_to_polarization(
        self, vector: Sequence[Scalar]
    ) -> tuple[Scalar | int, ...]:
        return embed_vector(
            vector,
            self.D_pol_ext,
            source_dimension=self.D_mom_ext,
        )

    def embed_momentum_to_spin(self, vector: Sequence[Scalar]) -> tuple[Scalar | int, ...]:
        return embed_vector(
            vector,
            self.D_spin,
            source_dimension=self.D_mom_ext,
        )

    def embed_polarization_to_spin(
        self, vector: Sequence[Scalar]
    ) -> tuple[Scalar | int, ...]:
        return embed_vector(
            vector,
            self.D_spin,
            source_dimension=self.D_pol_ext,
        )

    def embed_loop_to_spin(self, vector: Sequence[Scalar]) -> tuple[Scalar | int, ...]:
        return embed_vector(vector, self.D_spin, source_dimension=self.D_loop)


def embed_vector(
    vector: Sequence[Scalar],
    target_dimension: int,
    *,
    source_dimension: int | None = None,
    zero: Scalar | int = 0,
) -> tuple[Scalar | int, ...]:
    """Embed a coordinate vector by appending exact zero components.

    ``source_dimension`` makes call-site intent auditable and prevents a
    short or already-padded vector from being accepted accidentally.
    """
    target_dimension = _require_integer("target_dimension", target_dimension)
    if target_dimension < 0:
        raise ValueError("target_dimension must be non-negative")
    values = tuple(vector)
    if source_dimension is None:
        source_dimension = len(values)
    else:
        source_dimension = _require_integer("source_dimension", source_dimension)
        if source_dimension < 0:
            raise ValueError("source_dimension must be non-negative")
    if len(values) != source_dimension:
        raise ValueError(
            f"vector has dimension {len(values)}, expected {source_dimension}"
        )
    if target_dimension < source_dimension:
        raise ValueError("embedding cannot reduce the vector dimension")
    return values + (zero,) * (target_dimension - source_dimension)


def coordinate_embedding(
    source_dimension: int,
    target_dimension: int,
) -> tuple[tuple[int, ...], ...]:
    """Return the canonical zero-padding matrix from source to target."""
    source_dimension = _require_integer("source_dimension", source_dimension)
    target_dimension = _require_integer("target_dimension", target_dimension)
    if source_dimension < 0 or target_dimension < 0:
        raise ValueError("embedding dimensions must be non-negative")
    if target_dimension < source_dimension:
        raise ValueError("embedding cannot reduce the vector dimension")
    return tuple(
        tuple(1 if row == column else 0 for column in range(source_dimension))
        for row in range(target_dimension)
    )


def project_embedded_vector(
    vector: Sequence[Scalar],
    target_dimension: int,
    *,
    zero: Scalar | int = 0,
) -> tuple[Scalar, ...]:
    """Invert a zero-padding embedding, rejecting non-zero discarded tails."""
    target_dimension = _require_integer("target_dimension", target_dimension)
    values = tuple(vector)
    if target_dimension < 0 or target_dimension > len(values):
        raise ValueError("target_dimension must lie within the vector dimension")
    if any(component != zero for component in values[target_dimension:]):
        raise ValueError("cannot project a vector with a non-zero embedding tail")
    return values[:target_dimension]


@dataclass(frozen=True)
class SymbolicDimension:
    """An affine dimension ``constant + epsilon_coefficient * epsilon``."""

    constant: int
    epsilon_coefficient: int = 0

    def __post_init__(self) -> None:
        _require_integer("constant", self.constant)
        _require_integer("epsilon_coefficient", self.epsilon_coefficient)

    @property
    def expression(self) -> str:
        coefficient = self.epsilon_coefficient
        if coefficient == 0:
            return str(self.constant)
        sign = "+" if coefficient > 0 else "-"
        magnitude = abs(coefficient)
        epsilon_term = "epsilon" if magnitude == 1 else f"{magnitude}*epsilon"
        return f"{self.constant} {sign} {epsilon_term}"

    def substitute(self, epsilon: Any) -> Any:
        return self.constant + self.epsilon_coefficient * epsilon

    def as_metadata(self) -> dict[str, int | str]:
        return {
            "constant": self.constant,
            "epsilon_coefficient": self.epsilon_coefficient,
            "expression": self.expression,
        }


@dataclass(frozen=True)
class SchemeSubstitution:
    """Symbolic FDH/HV replacement rules for an amplitude profile."""

    scheme: str
    D_mom_ext: SymbolicDimension
    D_pol_ext: SymbolicDimension
    D_loop: SymbolicDimension
    D_spin: SymbolicDimension

    def __post_init__(self) -> None:
        if self.scheme not in {"FDH", "HV"}:
            raise ValueError("scheme must be FDH or HV")

    @property
    def substitutions(self) -> Mapping[str, str]:
        return MappingProxyType(
            {
                "D_mom_ext": self.D_mom_ext.expression,
                "D_pol_ext": self.D_pol_ext.expression,
                "D_loop": self.D_loop.expression,
                "D_spin": self.D_spin.expression,
            }
        )

    def as_metadata(self) -> dict[str, object]:
        """Return a JSON-serializable certificate fragment."""
        return {
            "scheme": self.scheme,
            "epsilon_symbol": "epsilon",
            "integer_sample": False,
            "substitutions": dict(self.substitutions),
        }


_FOUR = SymbolicDimension(4)
_FOUR_MINUS_TWO_EPSILON = SymbolicDimension(4, -2)

FDH_SUBSTITUTION = SchemeSubstitution(
    scheme="FDH",
    D_mom_ext=_FOUR,
    D_pol_ext=_FOUR,
    D_loop=_FOUR_MINUS_TWO_EPSILON,
    D_spin=_FOUR,
)

HV_SUBSTITUTION = SchemeSubstitution(
    scheme="HV",
    D_mom_ext=_FOUR,
    D_pol_ext=_FOUR,
    D_loop=_FOUR_MINUS_TWO_EPSILON,
    D_spin=_FOUR_MINUS_TWO_EPSILON,
)

SCHEME_SUBSTITUTIONS: Mapping[str, SchemeSubstitution] = MappingProxyType(
    {"FDH": FDH_SUBSTITUTION, "HV": HV_SUBSTITUTION}
)


def scheme_substitution(scheme: str) -> SchemeSubstitution:
    """Return immutable symbolic replacement metadata for FDH or HV."""
    if not isinstance(scheme, str):
        raise TypeError("scheme must be a string")
    key = scheme.upper()
    try:
        return SCHEME_SUBSTITUTIONS[key]
    except KeyError as exc:
        raise ValueError(f"unknown dimensional scheme: {scheme}") from exc


def _validate_modulus(modulus: int | None) -> int | None:
    if modulus is None:
        return None
    modulus = _require_integer("modulus", modulus)
    if modulus <= 2:
        raise ValueError("modulus must be greater than two")
    return modulus


def _normalise_value(value: object, modulus: int | None) -> AuditValue:
    if isinstance(value, bool):
        raise TypeError("audit values must be exact scalars, not bools")
    if isinstance(value, int):
        return value if modulus is None else value % modulus
    if isinstance(value, Fraction):
        if modulus is None:
            return value
        denominator = value.denominator % modulus
        if gcd(denominator, modulus) != 1:
            raise ValueError("fraction denominator is not invertible modulo modulus")
        return value.numerator * pow(denominator, -1, modulus) % modulus
    if isinstance(value, (tuple, list)):
        if not value:
            raise ValueError("audit vectors must not be empty")
        return tuple(_normalise_value(component, modulus) for component in value)
    raise TypeError(
        "audit values must be ints, Fractions, or nested tuples/lists of them"
    )


def _shape(value: AuditValue) -> tuple[Any, ...]:
    if isinstance(value, tuple):
        return (len(value), *(_shape(component) for component in value))
    return ()


def _require_same_shape(left: AuditValue, right: AuditValue) -> None:
    if _shape(left) != _shape(right):
        raise ValueError("all audit values must have the same nested shape")


def _value_add(
    left: AuditValue, right: AuditValue, modulus: int | None
) -> AuditValue:
    _require_same_shape(left, right)
    if isinstance(left, tuple) and isinstance(right, tuple):
        return tuple(_value_add(a, b, modulus) for a, b in zip(left, right))
    assert not isinstance(left, tuple) and not isinstance(right, tuple)
    value = left + right
    return value if modulus is None else int(value) % modulus


def _value_neg(value: AuditValue, modulus: int | None) -> AuditValue:
    if isinstance(value, tuple):
        return tuple(_value_neg(component, modulus) for component in value)
    result = -value
    return result if modulus is None else int(result) % modulus


def _value_sub(
    left: AuditValue, right: AuditValue, modulus: int | None
) -> AuditValue:
    return _value_add(left, _value_neg(right, modulus), modulus)


def _value_scale(
    value: AuditValue, coefficient: int, modulus: int | None
) -> AuditValue:
    if isinstance(value, tuple):
        return tuple(_value_scale(component, coefficient, modulus) for component in value)
    result = value * coefficient
    return result if modulus is None else int(result) % modulus


def _value_divide(
    value: AuditValue, denominator: int, modulus: int | None
) -> AuditValue:
    if denominator == 0:
        raise ZeroDivisionError("cannot divide an audit value by zero")
    if isinstance(value, tuple):
        return tuple(_value_divide(component, denominator, modulus) for component in value)
    if modulus is None:
        return Fraction(value) / denominator
    denominator %= modulus
    if gcd(denominator, modulus) != 1:
        raise ValueError("dimension separation is not invertible modulo modulus")
    return int(value) * pow(denominator, -1, modulus) % modulus


def _value_is_zero(value: AuditValue, modulus: int | None) -> bool:
    if isinstance(value, tuple):
        return all(_value_is_zero(component, modulus) for component in value)
    return value == 0 if modulus is None else int(value) % modulus == 0


@dataclass(frozen=True)
class LinearDSpinAudit:
    """Exact result of a fixed-``D_loop`` linearity and holdout audit."""

    D_loop: int
    fit_D_spin: int
    sample_dimensions: tuple[int, ...]
    holdout_dimensions: tuple[int, ...]
    base_at_D_loop: AuditValue
    scalar_slope: AuditValue
    residuals: Mapping[int, AuditValue]
    modulus: int | None
    passed: bool

    @property
    def c0(self) -> AuditValue:
        """Coefficient ``c^(0)`` in ``c(Ds)=c^(0)+(Ds-2)c^(1)``."""
        return _value_sub(
            self.base_at_D_loop,
            _value_scale(self.scalar_slope, self.D_loop - 2, self.modulus),
            self.modulus,
        )

    @property
    def c1(self) -> AuditValue:
        """Coefficient ``c^(1)`` in ``c(Ds)=c^(0)+(Ds-2)c^(1)``."""
        return self.scalar_slope

    def predict(self, D_spin: int) -> AuditValue:
        D_spin = _require_sample_dimension("D_spin", D_spin)
        if D_spin < self.D_loop:
            raise ValueError("D_spin must be greater than or equal to D_loop")
        return _value_add(
            self.base_at_D_loop,
            _value_scale(self.scalar_slope, D_spin - self.D_loop, self.modulus),
            self.modulus,
        )

    def matches_vector_scalar(
        self,
        vector_contribution: AuditValue,
        one_scalar_contribution: AuditValue,
    ) -> bool:
        """Check fitted pieces against an independently computed split."""
        vector = _normalise_value(vector_contribution, self.modulus)
        scalar = _normalise_value(one_scalar_contribution, self.modulus)
        _require_same_shape(self.base_at_D_loop, vector)
        _require_same_shape(self.scalar_slope, scalar)
        return _value_is_zero(
            _value_sub(self.base_at_D_loop, vector, self.modulus), self.modulus
        ) and _value_is_zero(
            _value_sub(self.scalar_slope, scalar, self.modulus), self.modulus
        )


def audit_linear_D_spin(
    samples: Mapping[int, object] | Iterable[tuple[int, object]],
    *,
    D_loop: int,
    fit_D_spin: int | None = None,
    modulus: int | None = None,
) -> LinearDSpinAudit:
    """Audit exact linear dependence on ``D_spin`` at fixed ``D_loop``.

    The sample at ``D_spin == D_loop`` and one non-baseline sample determine
    ``R(D_loop)`` and ``R_scalar``.  At least one further, unused spin value
    is required as a degree/holdout audit.  With ``modulus`` set, all
    operations are performed exactly modulo that integer; every required
    dimension separation must be invertible.
    """
    D_loop = _require_sample_dimension("D_loop", D_loop)
    modulus = _validate_modulus(modulus)

    if isinstance(samples, Mapping):
        items = list(samples.items())
    else:
        items = list(samples)
    if len(items) < 3:
        raise ValueError("at least three D_spin samples are required")

    values: dict[int, AuditValue] = {}
    for raw_dimension, raw_value in items:
        dimension = _require_sample_dimension("sample D_spin", raw_dimension)
        if dimension < D_loop:
            raise ValueError("sample D_spin must be greater than or equal to D_loop")
        if dimension in values:
            raise ValueError(f"duplicate D_spin sample: {dimension}")
        values[dimension] = _normalise_value(raw_value, modulus)

    dimensions = tuple(sorted(values))
    if D_loop not in values:
        raise ValueError("samples must include the D_spin == D_loop baseline")

    baseline = values[D_loop]
    for value in values.values():
        _require_same_shape(baseline, value)

    non_baseline = tuple(dimension for dimension in dimensions if dimension != D_loop)
    if len(non_baseline) < 2:
        raise ValueError("one fit point and one independent holdout are required")
    if fit_D_spin is None:
        fit_D_spin = non_baseline[0]
    else:
        fit_D_spin = _require_sample_dimension("fit_D_spin", fit_D_spin)
        if fit_D_spin == D_loop or fit_D_spin not in values:
            raise ValueError("fit_D_spin must name a sampled non-baseline dimension")

    slope = _value_divide(
        _value_sub(values[fit_D_spin], baseline, modulus),
        fit_D_spin - D_loop,
        modulus,
    )
    holdouts = tuple(
        dimension
        for dimension in dimensions
        if dimension not in {D_loop, fit_D_spin}
    )

    residuals: dict[int, AuditValue] = {}
    for dimension in dimensions:
        predicted = _value_add(
            baseline,
            _value_scale(slope, dimension - D_loop, modulus),
            modulus,
        )
        residuals[dimension] = _value_sub(values[dimension], predicted, modulus)
    passed = all(_value_is_zero(residuals[dimension], modulus) for dimension in holdouts)

    return LinearDSpinAudit(
        D_loop=D_loop,
        fit_D_spin=fit_D_spin,
        sample_dimensions=dimensions,
        holdout_dimensions=holdouts,
        base_at_D_loop=baseline,
        scalar_slope=slope,
        residuals=MappingProxyType(residuals),
        modulus=modulus,
        passed=passed,
    )


# ASCII spelling for callers that avoid mixed-case mathematical identifiers.
audit_linear_ds = audit_linear_D_spin


__all__ = [
    "DimensionProfile",
    "FDH_SUBSTITUTION",
    "HV_SUBSTITUTION",
    "LinearDSpinAudit",
    "SCHEME_SUBSTITUTIONS",
    "SchemeSubstitution",
    "StateCountDecomposition",
    "SymbolicDimension",
    "audit_linear_D_spin",
    "audit_linear_ds",
    "coordinate_embedding",
    "embed_vector",
    "project_embedded_vector",
    "scheme_substitution",
]
