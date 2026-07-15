"""Path-aware BDK H3/H4 five-gluon finite targets.

This is a target-only module.  It has no dependency on a numerator candidate,
an integral reduction, a master-integral coefficient vector, or an amplitude
assembly.  The formulae are the H3/H4 blocks of hep-ph/9302280v1.  All
logarithms are transported from a strict Euclidean anchor by integrating
``d log`` on a caller-supplied frozen path; all dilogarithms are delegated to
the public path transport in :mod:`complex_scalar_laurent`.

The common global ``i*c_Gamma`` is stripped, ``mu^2=1``, and the returned
quantity is the MSbar-renormalized pure-gluon primitive ``A^[1]``.  Both
``delta_R=0`` (FDH) and ``delta_R=1`` (HV) are supported.  The only H3 scheme
extension relative to the old Euclidean-only adapter is the universal BDK
``-delta_R/3`` term in ``V^g``.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
import json
from typing import Any, Mapping, Sequence

from flint import acb, arb, ctx

from .artifact_dag import canonical_json_hash
from .complex_scalar_laurent import (
    FrozenPlusI0Path,
    serialize_acb,
    transport_dilog,
)


SOURCE = {
    "authors": "Z. Bern, L. Dixon, D. A. Kosower",
    "identifier": "hep-ph/9302280v1",
    "abstract_url": "https://arxiv.org/abs/hep-ph/9302280v1",
    "pdf_url": "https://arxiv.org/pdf/hep-ph/9302280v1",
    "eprint_url": "https://export.arxiv.org/e-print/hep-ph/9302280v1",
    "pdf_sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
    "eprint_gzip_sha256": "394ded55f156be44872e4ae2871b94532b0ad0b1ea3d047b8d0d9227d9aaabd4",
    "decompressed_tex_sha256": "03724a4596cbb57bf08e22c778ee790a62f32f5f3bde0628ac83c6302798276b",
    "formula_locations": [
        "definitions_of_L0_L1_L2_Ls1",
        "universal_Vg_including_minus_delta_R_over_3",
        "adjacent_MHV_(1-,2-,3+,4+,5+)",
        "nonadjacent_MHV_(1-,2+,3-,4+,5+)",
        "Totalamp",
    ],
}

H3_HELICITIES = (-1, -1, 1, 1, 1)
H4_HELICITIES = (-1, 1, -1, 1, 1)
INVARIANT_ORDER = ("s12", "s23", "s34", "s45", "s51")


class BDKMixedSignPathTargetError(RuntimeError):
    """Raised when an exact point, path, branch, or target contract fails."""


def _fraction(value: Any, *, where: str) -> Fraction:
    if isinstance(value, bool):
        raise BDKMixedSignPathTargetError(f"{where} is not a rational")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        try:
            return Fraction(value)
        except (ValueError, ZeroDivisionError) as exc:
            raise BDKMixedSignPathTargetError(f"{where} is not a rational") from exc
    raise BDKMixedSignPathTargetError(f"{where} must be an integer or rational string")


def _qtext(value: Fraction) -> str:
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


@dataclass(frozen=True)
class GaussianQ:
    """An exact Gaussian rational with the small field operations BDK needs."""

    real: Fraction
    imag: Fraction = Fraction(0)

    @classmethod
    def parse(cls, value: Any, *, where: str) -> "GaussianQ":
        if isinstance(value, Mapping) and set(value) == {"re", "im"}:
            return cls(
                _fraction(value["re"], where=f"{where}.re"),
                _fraction(value["im"], where=f"{where}.im"),
            )
        return cls(_fraction(value, where=where))

    @classmethod
    def coerce(cls, value: Any) -> "GaussianQ":
        if isinstance(value, cls):
            return value
        if isinstance(value, Fraction):
            return cls(value)
        if isinstance(value, int) and not isinstance(value, bool):
            return cls(Fraction(value))
        return NotImplemented

    def __add__(self, other: Any) -> "GaussianQ":
        rhs = self.coerce(other)
        if rhs is NotImplemented:
            return NotImplemented
        return GaussianQ(self.real + rhs.real, self.imag + rhs.imag)

    __radd__ = __add__

    def __neg__(self) -> "GaussianQ":
        return GaussianQ(-self.real, -self.imag)

    def __sub__(self, other: Any) -> "GaussianQ":
        rhs = self.coerce(other)
        if rhs is NotImplemented:
            return NotImplemented
        return self + (-rhs)

    def __rsub__(self, other: Any) -> "GaussianQ":
        lhs = self.coerce(other)
        if lhs is NotImplemented:
            return NotImplemented
        return lhs - self

    def __mul__(self, other: Any) -> "GaussianQ":
        rhs = self.coerce(other)
        if rhs is NotImplemented:
            return NotImplemented
        return GaussianQ(
            self.real * rhs.real - self.imag * rhs.imag,
            self.real * rhs.imag + self.imag * rhs.real,
        )

    __rmul__ = __mul__

    def __truediv__(self, other: Any) -> "GaussianQ":
        rhs = self.coerce(other)
        if rhs is NotImplemented:
            return NotImplemented
        norm = rhs.real * rhs.real + rhs.imag * rhs.imag
        if norm == 0:
            raise BDKMixedSignPathTargetError("exact Gaussian-rational division by zero")
        return GaussianQ(
            (self.real * rhs.real + self.imag * rhs.imag) / norm,
            (self.imag * rhs.real - self.real * rhs.imag) / norm,
        )

    def __rtruediv__(self, other: Any) -> "GaussianQ":
        lhs = self.coerce(other)
        if lhs is NotImplemented:
            return NotImplemented
        return lhs / self

    def __pow__(self, exponent: int) -> "GaussianQ":
        if isinstance(exponent, bool) or not isinstance(exponent, int) or exponent < 0:
            raise BDKMixedSignPathTargetError("GaussianQ only supports nonnegative powers")
        result = GaussianQ(Fraction(1))
        base = self
        power = exponent
        while power:
            if power & 1:
                result *= base
            base *= base
            power >>= 1
        return result

    def is_zero(self) -> bool:
        return self.real == 0 and self.imag == 0

    def as_payload(self) -> str | dict[str, str]:
        if self.imag == 0:
            return _qtext(self.real)
        return {"re": _qtext(self.real), "im": _qtext(self.imag)}


def _acb_fraction(value: Fraction) -> Any:
    return acb(value.numerator) / value.denominator


def _acb_gaussian(value: GaussianQ) -> Any:
    return _acb_fraction(value.real) + acb(0, 1) * _acb_fraction(value.imag)


def _path_value(path: FrozenPlusI0Path, name: str, x: Any) -> Any:
    origin = path.euclidean_origin[name]
    endpoint = path.endpoint[name]
    eta = path.imaginary_lift_eta[name]
    e = _acb_fraction(origin.real) + acb(0, 1) * _acb_fraction(origin.imag)
    p = _acb_fraction(endpoint.real) + acb(0, 1) * _acb_fraction(endpoint.imag)
    return (1 - x) * e + x * p + acb(0, 1) * _acb_fraction(eta) * x * (1 - x)


def _path_derivative(path: FrozenPlusI0Path, name: str, x: Any) -> Any:
    origin = path.euclidean_origin[name]
    endpoint = path.endpoint[name]
    eta = path.imaginary_lift_eta[name]
    e = _acb_fraction(origin.real) + acb(0, 1) * _acb_fraction(origin.imag)
    p = _acb_fraction(endpoint.real) + acb(0, 1) * _acb_fraction(endpoint.imag)
    return p - e + acb(0, 1) * _acb_fraction(eta) * (1 - 2 * x)


def transport_continuous_log_minus(
    path: FrozenPlusI0Path,
    name: str,
    *,
    mu_squared: Fraction = Fraction(1),
    bits: int = 192,
    goal_bits: int = 150,
    depth_limit: int = 40,
    eval_limit: int = 200_000,
) -> tuple[Any, dict[str, Any]]:
    """Transport ``Log((-s-i0)/mu^2)`` by integrating ``s'/s``.

    No endpoint logarithm is evaluated.  The only direct logarithm is the
    unambiguous positive-real Euclidean anchor ``log((-E)/mu^2)``.
    """

    if name not in path.invariant_order:
        raise BDKMixedSignPathTargetError(f"unknown path invariant {name}")
    if mu_squared <= 0 or bits < 64 or not 32 <= goal_bits < bits:
        raise BDKMixedSignPathTargetError("invalid log transport precision or scale")
    origin = path.euclidean_origin[name]
    if origin.imag != 0 or origin.real >= 0:
        raise BDKMixedSignPathTargetError("log transport anchor is not strict Euclidean")
    calls = {"total": 0, "analytic": 0}
    with ctx.workprec(bits):
        anchor_argument = _acb_fraction((-origin.real) / mu_squared)
        anchor = anchor_argument.log()

        def integrand(x: Any, analytic: bool) -> Any:
            calls["total"] += 1
            calls["analytic"] += int(bool(analytic))
            return _path_derivative(path, name, x) / _path_value(path, name, x)

        tolerance = arb(2) ** (-goal_bits)
        try:
            integral = acb.integral(
                integrand,
                arb(0),
                arb(1),
                rel_tol=tolerance,
                abs_tol=tolerance,
                depth_limit=depth_limit,
                eval_limit=eval_limit,
            )
        except Exception as exc:
            raise BDKMixedSignPathTargetError(
                f"dlog transport failed for {name}: {exc}"
            ) from exc
        transported = anchor + integral
        if not transported.is_finite():
            raise BDKMixedSignPathTargetError(f"dlog transport for {name} is non-finite")
        metadata = {
            "invariant": name,
            "quantity": f"Log((-{name}-i0)/mu_squared)",
            "anchor": "positive_real_principal_log_at_strict_Euclidean_x0",
            "transport_equation": "Log(-s(1)/mu2)=Log(-s(0)/mu2)+integral(sprime/s,0,1)",
            "endpoint_principal_log_evaluated": False,
            "working_bits": bits,
            "goal_bits": goal_bits,
            "depth_limit": depth_limit,
            "eval_limit": eval_limit,
            "callback_count": calls["total"],
            "analytic_callback_count": calls["analytic"],
        }
        return transported, metadata


def _sympy_path(path: FrozenPlusI0Path, name: str, x: Any) -> Any:
    import sympy as sp

    origin = path.euclidean_origin[name]
    endpoint = path.endpoint[name]
    eta = path.imaginary_lift_eta[name]
    e = sp.Rational(origin.real.numerator, origin.real.denominator) + sp.I * sp.Rational(
        origin.imag.numerator, origin.imag.denominator
    )
    p = sp.Rational(endpoint.real.numerator, endpoint.real.denominator) + sp.I * sp.Rational(
        endpoint.imag.numerator, endpoint.imag.denominator
    )
    h = sp.Rational(eta.numerator, eta.denominator)
    return sp.expand((1 - x) * e + x * p + sp.I * h * x * (1 - x))


def _polynomial_nonzero_record(expression: Any, *, label: str, x: Any) -> dict[str, Any]:
    import sympy as sp

    real = sp.Poly(sp.expand(sp.re(expression)), x, domain=sp.QQ)
    imag = sp.Poly(sp.expand(sp.im(expression)), x, domain=sp.QQ)
    raw_gcd = sp.gcd(real, imag)
    gcd = raw_gcd if raw_gcd.is_zero else raw_gcd.monic()
    degree = -1 if gcd.is_zero else int(gcd.degree())
    endpoint0 = sp.expand(expression.subs(x, 0))
    endpoint1 = sp.expand(expression.subs(x, 1))
    passed = degree == 0 and endpoint0 != 0 and endpoint1 != 0
    core = {
        "letter": label,
        "real_coefficients_descending": [str(value) for value in real.all_coeffs()],
        "imaginary_coefficients_descending": [str(value) for value in imag.all_coeffs()],
        "gcd_degree": degree,
        "gcd_coefficients_descending": [str(value) for value in gcd.all_coeffs()],
        "endpoint_x0": str(endpoint0),
        "endpoint_x1": str(endpoint1),
        "nonzero_on_closed_path": passed,
    }
    return {**core, "record_sha256": canonical_json_hash(core)}


def certify_bdk_function_path(path: FrozenPlusI0Path, helicity_id: str) -> dict[str, Any]:
    """Certify every invariant and composite denominator used by H3 or H4."""

    import sympy as sp

    if tuple(path.invariant_order) != INVARIANT_ORDER:
        raise BDKMixedSignPathTargetError("BDK invariant order changed")
    x = sp.Symbol("x", real=True)
    z = {name: _sympy_path(path, name, x) for name in INVARIANT_ORDER}
    letters: list[tuple[str, Any]] = [(name, z[name]) for name in INVARIANT_ORDER]
    if helicity_id == "H3":
        letters.append(("1-s23/s51 numerator: s51-s23", z["s51"] - z["s23"]))
    elif helicity_id == "H4":
        letters.extend(
            [
                ("1-s23/s51 numerator: s51-s23", z["s51"] - z["s23"]),
                ("1-s34/s51 numerator: s51-s34", z["s51"] - z["s34"]),
                (
                    "1-s23/s51-s34/s51 numerator: s51-s23-s34",
                    z["s51"] - z["s23"] - z["s34"],
                ),
                ("1-s12/s34 numerator: s34-s12", z["s34"] - z["s12"]),
                ("1-s51/s34 numerator: s34-s51", z["s34"] - z["s51"]),
                (
                    "1-s12/s34-s51/s34 numerator: s34-s12-s51",
                    z["s34"] - z["s12"] - z["s51"],
                ),
            ]
        )
    else:
        raise BDKMixedSignPathTargetError("helicity_id must be H3 or H4")
    records = [
        _polynomial_nonzero_record(expression, label=label, x=x)
        for label, expression in letters
    ]
    if not all(row["nonzero_on_closed_path"] for row in records):
        failed = [row["letter"] for row in records if not row["nonzero_on_closed_path"]]
        raise BDKMixedSignPathTargetError(f"BDK function path hits {failed}")
    core = {
        "path_id": path.path_id,
        "helicity_id": helicity_id,
        "method": "exact_Re_Im_Q_polynomial_gcd_degree_zero_and_nonzero_endpoints",
        "records": records,
        "all_BDK_function_letters_nonzero_on_closed_path": True,
    }
    return {**core, "certificate_sha256": canonical_json_hash(core)}


def _pair_rows(raw: Any, *, label: str) -> tuple[tuple[GaussianQ, GaussianQ], ...]:
    if isinstance(raw, (str, bytes)) or not isinstance(raw, Sequence) or len(raw) != 5:
        raise BDKMixedSignPathTargetError(f"{label} must contain five two-spinors")
    rows = []
    for row_index, row in enumerate(raw):
        if isinstance(row, (str, bytes)) or not isinstance(row, Sequence) or len(row) != 2:
            raise BDKMixedSignPathTargetError(f"{label}[{row_index}] is malformed")
        rows.append(
            tuple(
                GaussianQ.parse(value, where=f"{label}[{row_index}][{column}]")
                for column, value in enumerate(row)
            )
        )
    return tuple(rows)  # type: ignore[return-value]


def _det(left: tuple[GaussianQ, GaussianQ], right: tuple[GaussianQ, GaussianQ]) -> GaussianQ:
    return left[0] * right[1] - left[1] * right[0]


@dataclass(frozen=True)
class ValidatedBDKPoint:
    point_id: str
    helicity_id: str
    lambdas: tuple[tuple[GaussianQ, GaussianQ], ...]
    tildes: tuple[tuple[GaussianQ, GaussianQ], ...]
    invariants: tuple[Fraction, ...]
    endpoint_spinor_root: str

    def angle(self, left: int, right: int) -> GaussianQ:
        return _det(self.lambdas[left], self.lambdas[right])

    def square(self, left: int, right: int) -> GaussianQ:
        return -_det(self.tildes[left], self.tildes[right])


def validate_bdk_point(
    point: Mapping[str, Any], path: FrozenPlusI0Path, helicity_id: str
) -> ValidatedBDKPoint:
    """Validate exact Q(i) spinors, momentum conservation, and path endpoint."""

    if not isinstance(point, Mapping):
        raise BDKMixedSignPathTargetError("point must be a mapping")
    expected_helicities = H3_HELICITIES if helicity_id == "H3" else (
        H4_HELICITIES if helicity_id == "H4" else None
    )
    if expected_helicities is None:
        raise BDKMixedSignPathTargetError("helicity_id must be H3 or H4")
    helicities = tuple(point.get("helicities", ()))
    if helicities != expected_helicities:
        raise BDKMixedSignPathTargetError(f"{helicity_id} helicity assignment changed")
    lambdas = _pair_rows(point.get("lambdas"), label="lambdas")
    tildes = _pair_rows(point.get("tilde_lambdas"), label="tilde_lambdas")
    if tuple(path.invariant_order) != INVARIANT_ORDER:
        raise BDKMixedSignPathTargetError("path invariant order changed")
    invariants = tuple(path.endpoint[name].real for name in INVARIANT_ORDER)
    if any(path.endpoint[name].imag != 0 for name in INVARIANT_ORDER):
        raise BDKMixedSignPathTargetError("BDK v1 endpoint invariants must be real boundary values")

    def angle(left: int, right: int) -> GaussianQ:
        return _det(lambdas[left], lambdas[right])

    def square(left: int, right: int) -> GaussianQ:
        return -_det(tildes[left], tildes[right])

    rebuilt = tuple(
        angle(index, (index + 1) % 5) * square((index + 1) % 5, index)
        for index in range(5)
    )
    expected = tuple(GaussianQ(value) for value in invariants)
    if rebuilt != expected:
        raise BDKMixedSignPathTargetError("Q(i) spinors do not reproduce path endpoint invariants")
    total = tuple(
        sum((lambdas[leg][row] * tildes[leg][column] for leg in range(5)), GaussianQ(Fraction(0)))
        for row in range(2)
        for column in range(2)
    )
    if any(not value.is_zero() for value in total):
        raise BDKMixedSignPathTargetError("Q(i) spinors do not conserve momentum")
    pair_brackets = {
        f"angle_{left + 1}{right + 1}": angle(left, right).as_payload()
        for left in range(5)
        for right in range(left + 1, 5)
    }
    pair_brackets.update(
        {
            f"square_{left + 1}{right + 1}": square(left, right).as_payload()
            for left in range(5)
            for right in range(left + 1, 5)
        }
    )
    if any(GaussianQ.parse(value, where=key).is_zero() for key, value in pair_brackets.items()):
        raise BDKMixedSignPathTargetError("a required endpoint spinor bracket vanishes")
    spinor_payload = {
        "point_id": str(point.get("point_id", path.path_id)),
        "helicity_id": helicity_id,
        "lambdas": [[value.as_payload() for value in row] for row in lambdas],
        "tilde_lambdas": [[value.as_payload() for value in row] for row in tildes],
        "pair_brackets": pair_brackets,
        "momentum_conservation_exact": True,
        "adjacent_invariants": [_qtext(value) for value in invariants],
    }
    return ValidatedBDKPoint(
        point_id=str(point.get("point_id", path.path_id)),
        helicity_id=helicity_id,
        lambdas=lambdas,
        tildes=tildes,
        invariants=invariants,
        endpoint_spinor_root=canonical_json_hash(spinor_payload),
    )


def _transport_logs(
    path: FrozenPlusI0Path,
    *,
    bits: int,
    goal_bits: int,
    depth_limit: int,
    eval_limit: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    logs: dict[str, Any] = {}
    records = []
    for name in INVARIANT_ORDER:
        value, record = transport_continuous_log_minus(
            path,
            name,
            bits=bits,
            goal_bits=goal_bits,
            depth_limit=depth_limit,
            eval_limit=eval_limit,
        )
        logs[name] = value
        records.append(record)
    return logs, records


def _endpoint_invariants(path: FrozenPlusI0Path) -> dict[str, Any]:
    return {name: _acb_fraction(path.endpoint[name].real) for name in INVARIANT_ORDER}


def _universal_vg(logs: Mapping[str, Any], *, delta_R: int) -> Any:
    ordered = [logs[name] for name in INVARIANT_ORDER]
    logs_mu_over_minus_s = [-value for value in ordered]
    value = -sum((entry * entry for entry in logs_mu_over_minus_s), acb(0)) / 2
    value += sum(
        (
            (ordered[index] - ordered[(index + 1) % 5])
            * (ordered[(index + 2) % 5] - ordered[(index + 3) % 5])
            for index in range(5)
        ),
        acb(0),
    )
    value += 5 * arb.pi() ** 2 / 6 - acb(delta_R) / 3
    return value


def _l0(ratio: Any, log_ratio: Any) -> Any:
    return log_ratio / (1 - ratio)


def _l1(ratio: Any, log_ratio: Any) -> Any:
    return (log_ratio + 1 - ratio) / (1 - ratio) ** 2


def _l2(ratio: Any, log_ratio: Any) -> Any:
    return (log_ratio - (ratio - 1 / ratio) / 2) / (1 - ratio) ** 3


def _transport_ls1(
    path: FrozenPlusI0Path,
    logs: Mapping[str, Any],
    endpoint: Mapping[str, Any],
    *,
    first_name: str,
    second_name: str,
    denominator_name: str,
    bits: int,
    goal_bits: int,
    depth_limit: int,
    eval_limit: int,
) -> tuple[Any, list[dict[str, Any]]]:
    first_dilog, first_record = transport_dilog(
        path,
        channel_name=denominator_name,
        mass_name=first_name,
        bits=bits,
        goal_bits=goal_bits,
        depth_limit=depth_limit,
        eval_limit=eval_limit,
    )
    second_dilog, second_record = transport_dilog(
        path,
        channel_name=denominator_name,
        mass_name=second_name,
        bits=bits,
        goal_bits=goal_bits,
        depth_limit=depth_limit,
        eval_limit=eval_limit,
    )
    r1 = endpoint[first_name] / endpoint[denominator_name]
    r2 = endpoint[second_name] / endpoint[denominator_name]
    log_r1 = logs[first_name] - logs[denominator_name]
    log_r2 = logs[second_name] - logs[denominator_name]
    denominator = 1 - r1 - r2
    value = (
        first_dilog
        + second_dilog
        + log_r1 * log_r2
        - arb.pi() ** 2 / 6
        + denominator * (_l0(r1, log_r1) + _l0(r2, log_r2))
    ) / denominator**2
    records = [
        {**first_record, "endpoint_principal_polylog_evaluated": False},
        {**second_record, "endpoint_principal_polylog_evaluated": False},
    ]
    return value, records


def _evaluate_h3(
    point: ValidatedBDKPoint,
    path: FrozenPlusI0Path,
    logs: Mapping[str, Any],
    endpoint: Mapping[str, Any],
    *,
    delta_R: int,
) -> tuple[Any, dict[str, Any]]:
    angle = point.angle
    square = point.square
    s23, s51 = point.invariants[1], point.invariants[4]
    tree = angle(0, 1) ** 4
    for index in range(5):
        tree /= angle(index, (index + 1) % 5)
    tree_acb = _acb_gaussian(tree)
    vg = _universal_vg(logs, delta_R=delta_R)
    vf = (logs["s23"] + logs["s51"]) / 2 - 2
    vs = -vf / 3 + acb(2) / 9
    ratio = endpoint["s23"] / endpoint["s51"]
    log_ratio = logs["s23"] - logs["s51"]
    l0 = _l0(ratio, log_ratio)
    l2 = _l2(ratio, log_ratio)

    common = (
        angle(1, 2) * square(2, 3) * angle(3, 0)
        + angle(1, 3) * square(3, 4) * angle(4, 0)
    )
    ff_prefactor = GaussianQ(Fraction(-1, 2)) * angle(0, 1) ** 2 * common
    ff_prefactor /= angle(1, 2) * angle(2, 3) * angle(3, 4) * angle(4, 0) * s51
    ff = _acb_gaussian(ff_prefactor) * l0

    fs_l2_prefactor = GaussianQ(Fraction(-1, 3))
    fs_l2_prefactor *= square(2, 3) * angle(3, 0) * angle(1, 3) * square(3, 4) * common
    fs_l2_prefactor /= angle(2, 3) * angle(3, 4) * s51**3
    fs = _acb_gaussian(fs_l2_prefactor) * l2 - ff / 3
    fs -= _acb_gaussian(
        GaussianQ(Fraction(1, 3))
        * angle(2, 4)
        * square(2, 4) ** 3
        / (square(0, 1) * square(1, 2) * angle(2, 3) * angle(3, 4) * square(4, 0))
    )
    fs += _acb_gaussian(
        GaussianQ(Fraction(1, 3))
        * angle(0, 1)
        * square(2, 4) ** 2
        / (square(1, 2) * angle(2, 3) * angle(3, 4) * square(4, 0))
    )
    fs += _acb_gaussian(
        GaussianQ(Fraction(1, 6))
        * angle(0, 1)
        * square(2, 3)
        * angle(3, 0)
        * angle(1, 3)
        * square(3, 4)
        / (s23 * angle(2, 3) * angle(3, 4) * s51)
    )
    v_total = vg + 4 * vf + vs
    finite = tree_acb * v_total + 4 * ff + fs
    return finite, {
        "tree_stripped_exact": tree.as_payload(),
        "Vg": vg,
        "Vf": vf,
        "Vs": vs,
        "V_total": v_total,
        "L0_s23_over_s51": l0,
        "L2_s23_over_s51": l2,
        "Ff": ff,
        "Fs": fs,
        "dilog_transport_records": [],
    }


def _evaluate_h4(
    point: ValidatedBDKPoint,
    path: FrozenPlusI0Path,
    logs: Mapping[str, Any],
    endpoint: Mapping[str, Any],
    *,
    delta_R: int,
    bits: int,
    goal_bits: int,
    depth_limit: int,
    eval_limit: int,
    transported_ls1: tuple[Any, Any, list[dict[str, Any]]] | None = None,
) -> tuple[Any, dict[str, Any]]:
    angle = point.angle
    square = point.square
    invariants = point.invariants
    tree = angle(0, 2) ** 4
    for index in range(5):
        tree /= angle(index, (index + 1) % 5)
    tree_acb = _acb_gaussian(tree)
    vg = _universal_vg(logs, delta_R=delta_R)
    vf = (logs["s34"] + logs["s51"]) / 2 - 2
    vs = -vf / 3 + acb(2) / 9

    if transported_ls1 is None:
        ls_23_34_over_51, records_1 = _transport_ls1(
            path,
            logs,
            endpoint,
            first_name="s23",
            second_name="s34",
            denominator_name="s51",
            bits=bits,
            goal_bits=goal_bits,
            depth_limit=depth_limit,
            eval_limit=eval_limit,
        )
        ls_12_51_over_34, records_2 = _transport_ls1(
            path,
            logs,
            endpoint,
            first_name="s12",
            second_name="s51",
            denominator_name="s34",
            bits=bits,
            goal_bits=goal_bits,
            depth_limit=depth_limit,
            eval_limit=eval_limit,
        )
        dilog_records = records_1 + records_2
    else:
        ls_23_34_over_51, ls_12_51_over_34, dilog_records = transported_ls1
    r23_51 = endpoint["s23"] / endpoint["s51"]
    r34_51 = endpoint["s34"] / endpoint["s51"]
    r12_34 = endpoint["s12"] / endpoint["s34"]
    r51_34 = endpoint["s51"] / endpoint["s34"]
    log_23_51 = logs["s23"] - logs["s51"]
    log_34_51 = logs["s34"] - logs["s51"]
    log_12_34 = logs["s12"] - logs["s34"]
    log_51_34 = logs["s51"] - logs["s34"]

    ff_1_prefactor = -angle(0, 2) ** 2 * angle(3, 0) * square(1, 3) ** 2
    ff_1_prefactor /= angle(3, 4) * angle(4, 0) * invariants[4] ** 2
    ff_1 = _acb_gaussian(ff_1_prefactor) * ls_23_34_over_51
    ff_2_prefactor = angle(0, 2) ** 2 * angle(4, 2) * square(1, 4) ** 2
    ff_2_prefactor /= angle(2, 3) * angle(3, 4) * invariants[2] ** 2
    ff_2 = _acb_gaussian(ff_2_prefactor) * ls_12_51_over_34
    spinor_chain = (
        angle(0, 4) * square(4, 1) * angle(1, 2)
        - angle(2, 3) * square(3, 1) * angle(1, 0)
    )
    ff_3_prefactor = GaussianQ(Fraction(-1, 2)) * angle(0, 2) ** 3 * spinor_chain
    for index in range(5):
        ff_3_prefactor /= angle(index, (index + 1) % 5)
    ff_3_prefactor /= invariants[4]
    ff_3 = _acb_gaussian(ff_3_prefactor) * _l0(r34_51, log_34_51)
    ff = ff_1 + ff_2 + ff_3

    fs_1_prefactor = -(
        angle(0, 1)
        * angle(1, 2)
        * angle(2, 3)
        * angle(3, 0) ** 2
        * square(1, 3) ** 2
    )
    fs_1_prefactor /= angle(3, 4) * angle(4, 0) * angle(1, 3) ** 2 * invariants[4] ** 2
    fs_1 = _acb_gaussian(fs_1_prefactor) * (
        2 * ls_23_34_over_51 + _l1(r23_51, log_23_51) + _l1(r34_51, log_34_51)
    )
    fs_2_prefactor = (
        angle(2, 1)
        * angle(1, 0)
        * angle(0, 4)
        * angle(4, 2) ** 2
        * square(1, 4) ** 2
    )
    fs_2_prefactor /= angle(4, 3) * angle(3, 2) * angle(1, 4) ** 2 * invariants[2] ** 2
    fs_2 = _acb_gaussian(fs_2_prefactor) * (
        2 * ls_12_51_over_34 + _l1(r12_34, log_12_34) + _l1(r51_34, log_51_34)
    )
    fs_3_prefactor = GaussianQ(Fraction(2, 3))
    fs_3_prefactor *= angle(1, 2) ** 2 * angle(3, 0) ** 3 * square(1, 3) ** 3
    fs_3_prefactor /= angle(3, 4) * angle(4, 0) * angle(1, 3) * invariants[4] ** 3
    fs_3 = _acb_gaussian(fs_3_prefactor) * _l2(r23_51, log_23_51)
    fs_4_prefactor = GaussianQ(Fraction(-2, 3))
    fs_4_prefactor *= angle(1, 0) ** 2 * angle(4, 2) ** 3 * square(1, 4) ** 3
    fs_4_prefactor /= angle(4, 3) * angle(3, 2) * angle(1, 4) * invariants[2] ** 3
    fs_4 = _acb_gaussian(fs_4_prefactor) * _l2(r12_34, log_12_34)
    fs_5_bracket = (
        GaussianQ(Fraction(1, 3))
        * angle(0, 2)
        * square(1, 3)
        * square(1, 4)
        * spinor_chain
        / angle(3, 4)
    )
    fs_5_bracket += (
        GaussianQ(Fraction(2, 3))
        * angle(0, 1) ** 2
        * angle(2, 3) ** 2
        * angle(3, 0)
        * square(1, 3) ** 3
        / (angle(3, 4) * angle(4, 0) * angle(1, 3))
    )
    fs_5_bracket -= (
        GaussianQ(Fraction(2, 3))
        * angle(2, 1) ** 2
        * angle(0, 4) ** 2
        * angle(4, 2)
        * square(1, 4) ** 3
        / (angle(4, 3) * angle(3, 2) * angle(1, 4))
    )
    fs_5 = (
        _acb_gaussian(fs_5_bracket)
        * _l2(r34_51, log_34_51)
        / _acb_fraction(invariants[4] ** 3)
    )
    fs_6_prefactor = GaussianQ(Fraction(1, 6)) * angle(0, 2) ** 3 * spinor_chain
    for index in range(5):
        fs_6_prefactor /= angle(index, (index + 1) % 5)
    fs_6_prefactor /= invariants[4]
    fs_6 = _acb_gaussian(fs_6_prefactor) * _l0(r34_51, log_34_51)
    fs_7 = _acb_gaussian(
        GaussianQ(Fraction(1, 3))
        * square(1, 3) ** 2
        * square(1, 4) ** 2
        / (square(0, 1) * square(1, 2) * square(2, 3) * angle(3, 4) * square(4, 0))
    )
    fs_8 = -_acb_gaussian(
        GaussianQ(Fraction(1, 3))
        * angle(0, 1)
        * angle(3, 0) ** 2
        * square(1, 3) ** 3
        / (
            angle(3, 4)
            * angle(4, 0)
            * angle(1, 3)
            * square(1, 2)
            * square(2, 3)
            * invariants[4]
        )
    )
    fs_9 = _acb_gaussian(
        GaussianQ(Fraction(1, 3))
        * angle(2, 1)
        * angle(4, 2) ** 2
        * square(1, 4) ** 3
        / (
            angle(4, 3)
            * angle(3, 2)
            * angle(1, 4)
            * square(1, 0)
            * square(0, 4)
            * invariants[2]
        )
    )
    fs_10 = _acb_gaussian(
        GaussianQ(Fraction(1, 6))
        * angle(0, 2) ** 2
        * square(1, 3)
        * square(1, 4)
        / (invariants[2] * angle(3, 4) * invariants[4])
    )
    fs = fs_1 + fs_2 + fs_3 + fs_4 + fs_5 + fs_6 + fs_7 + fs_8 + fs_9 + fs_10
    v_total = vg + 4 * vf + vs
    finite = tree_acb * v_total + 4 * ff + fs
    return finite, {
        "tree_stripped_exact": tree.as_payload(),
        "Vg": vg,
        "Vf": vf,
        "Vs": vs,
        "V_total": v_total,
        "Ls1_s23_s34_over_s51": ls_23_34_over_51,
        "Ls1_s12_s51_over_s34": ls_12_51_over_34,
        "L0_s34_over_s51": _l0(r34_51, log_34_51),
        "Ff": ff,
        "Fs": fs,
        "dilog_transport_records": dilog_records,
    }


def _serialize_target(
    *,
    validated: ValidatedBDKPoint,
    path: FrozenPlusI0Path,
    helicity_id: str,
    delta_R: int,
    bits: int,
    minimum_relative_accuracy_bits: int,
    certificate: Mapping[str, Any],
    log_records: Sequence[Mapping[str, Any]],
    finite: Any,
    transcription: Mapping[str, Any],
) -> dict[str, Any]:
    if not finite.is_finite():
        raise BDKMixedSignPathTargetError("BDK target is non-finite")
    observed = int(finite.rel_accuracy_bits())
    if observed < minimum_relative_accuracy_bits:
        raise BDKMixedSignPathTargetError(
            f"BDK target has {observed} reliable bits; required {minimum_relative_accuracy_bits}"
        )
    serialized_transcription = {
        key: value
        if key in {"tree_stripped_exact", "dilog_transport_records"}
        else serialize_acb(value, bits=bits)
        for key, value in transcription.items()
    }
    scheme = "FDH" if delta_R == 0 else "HV"
    core = {
        "schema_version": 1,
        "source": dict(SOURCE),
        "point_id": validated.point_id,
        "path_id": path.path_id,
        "helicity_id": helicity_id,
        "endpoint_spinor_root": validated.endpoint_spinor_root,
        "function_path_certificate": dict(certificate),
        "log_transport_records": [dict(record) for record in log_records],
        "transcription": serialized_transcription,
        "finite_target": {
            "value": serialize_acb(finite, bits=bits),
            "global_i_stripped": True,
            "c_Gamma_stripped": True,
            "leading_color": "pure_gluon_A^[1]_{5;1}",
            "renormalization": "MSbar",
            "scheme": scheme,
            "delta_R": delta_R,
            "mu_squared": 1,
            "minimum_relative_accuracy_bits": observed,
        },
        "analytic_continuation": {
            "prescription": "+i0",
            "continuous_path_transport": True,
            "endpoint_principal_log_or_polylog_fallback": False,
            "log_method": "Euclidean_anchor_plus_integral_dlog",
            "dilog_method": "public_complex_scalar_transport_dilog",
        },
        "scope_boundary": {
            "candidate_read": False,
            "finite_candidate_read": False,
            "reduction_read": False,
            "formal_artifact_write": False,
        },
    }
    return {**core, "target_sha256": canonical_json_hash(core)}


def evaluate_bdk_mixed_sign_path_target_schemes(
    point: Mapping[str, Any],
    path: FrozenPlusI0Path,
    *,
    helicity_id: str,
    bits: int = 192,
    goal_bits: int = 150,
    minimum_relative_accuracy_bits: int = 120,
    depth_limit: int = 40,
    eval_limit: int = 200_000,
) -> dict[str, Any]:
    """Evaluate FDH and HV while transporting every branch function once."""

    if bits < 96 or not 32 <= goal_bits < bits:
        raise BDKMixedSignPathTargetError("invalid target precision")
    certificate = certify_bdk_function_path(path, helicity_id)
    validated = validate_bdk_point(point, path, helicity_id)
    with ctx.workprec(bits):
        logs, log_records = _transport_logs(
            path,
            bits=bits,
            goal_bits=goal_bits,
            depth_limit=depth_limit,
            eval_limit=eval_limit,
        )
        endpoint = _endpoint_invariants(path)
        transported_ls1 = None
        if helicity_id == "H4":
            first, first_records = _transport_ls1(
                path,
                logs,
                endpoint,
                first_name="s23",
                second_name="s34",
                denominator_name="s51",
                bits=bits,
                goal_bits=goal_bits,
                depth_limit=depth_limit,
                eval_limit=eval_limit,
            )
            second, second_records = _transport_ls1(
                path,
                logs,
                endpoint,
                first_name="s12",
                second_name="s51",
                denominator_name="s34",
                bits=bits,
                goal_bits=goal_bits,
                depth_limit=depth_limit,
                eval_limit=eval_limit,
            )
            transported_ls1 = (first, second, first_records + second_records)
        targets: dict[str, Any] = {}
        for delta_R, scheme in ((0, "FDH"), (1, "HV")):
            if helicity_id == "H3":
                finite, transcription = _evaluate_h3(
                    validated, path, logs, endpoint, delta_R=delta_R
                )
            else:
                finite, transcription = _evaluate_h4(
                    validated,
                    path,
                    logs,
                    endpoint,
                    delta_R=delta_R,
                    bits=bits,
                    goal_bits=goal_bits,
                    depth_limit=depth_limit,
                    eval_limit=eval_limit,
                    transported_ls1=transported_ls1,
                )
            targets[scheme] = _serialize_target(
                validated=validated,
                path=path,
                helicity_id=helicity_id,
                delta_R=delta_R,
                bits=bits,
                minimum_relative_accuracy_bits=minimum_relative_accuracy_bits,
                certificate=certificate,
                log_records=log_records,
                finite=finite,
                transcription=transcription,
            )
        evidence = {
            "point_id": validated.point_id,
            "path_id": path.path_id,
            "helicity_id": helicity_id,
            "scheme_order": ["FDH", "HV"],
            "log_transport_execution_count": len(INVARIANT_ORDER),
            "dilog_transport_execution_count": 0 if helicity_id == "H3" else 4,
            "scheme_transport_reuse": True,
            "each_scheme_has_independent_target_sha256": True,
            "target_sha256s": [targets[scheme]["target_sha256"] for scheme in ("FDH", "HV")],
        }
        return {
            "targets": targets,
            "transport_deduplication": evidence,
            "scheme_pair_sha256": canonical_json_hash(evidence),
        }


def evaluate_bdk_mixed_sign_path_target(
    point: Mapping[str, Any],
    path: FrozenPlusI0Path,
    *,
    helicity_id: str,
    delta_R: int,
    bits: int = 192,
    goal_bits: int = 150,
    minimum_relative_accuracy_bits: int = 120,
    depth_limit: int = 40,
    eval_limit: int = 200_000,
) -> dict[str, Any]:
    """Evaluate exactly one requested scheme on the frozen path."""

    if delta_R not in (0, 1):
        raise BDKMixedSignPathTargetError("delta_R must be 0 (FDH) or 1 (HV)")
    if bits < 96 or not 32 <= goal_bits < bits:
        raise BDKMixedSignPathTargetError("invalid target precision")
    certificate = certify_bdk_function_path(path, helicity_id)
    validated = validate_bdk_point(point, path, helicity_id)
    with ctx.workprec(bits):
        logs, log_records = _transport_logs(
            path,
            bits=bits,
            goal_bits=goal_bits,
            depth_limit=depth_limit,
            eval_limit=eval_limit,
        )
        endpoint = _endpoint_invariants(path)
        if helicity_id == "H3":
            finite, transcription = _evaluate_h3(
                validated, path, logs, endpoint, delta_R=delta_R
            )
        else:
            finite, transcription = _evaluate_h4(
                validated,
                path,
                logs,
                endpoint,
                delta_R=delta_R,
                bits=bits,
                goal_bits=goal_bits,
                depth_limit=depth_limit,
                eval_limit=eval_limit,
            )
        return _serialize_target(
            validated=validated,
            path=path,
            helicity_id=helicity_id,
            delta_R=delta_R,
            bits=bits,
            minimum_relative_accuracy_bits=minimum_relative_accuracy_bits,
            certificate=certificate,
            log_records=log_records,
            finite=finite,
            transcription=transcription,
        )


def euclidean_constant_ratio_path(
    point_id: str, adjacent_invariants: Sequence[Any]
) -> FrozenPlusI0Path:
    """Make a diagnostic Euclidean loop with constant invariant ratios."""

    if len(adjacent_invariants) != 5:
        raise BDKMixedSignPathTargetError("five adjacent invariants are required")
    values = [_fraction(value, where=f"adjacent_invariants[{index}]") for index, value in enumerate(adjacent_invariants)]
    if any(value >= 0 for value in values):
        raise BDKMixedSignPathTargetError("diagnostic Euclidean path requires negative invariants")
    payload = {
        "path_id": point_id,
        "invariant_order": list(INVARIANT_ORDER),
        "euclidean_origin": [_qtext(value) for value in values],
        "endpoint": [_qtext(value) for value in values],
        "imaginary_lift_eta": [_qtext(-value) for value in values],
        "formula": "(1-x)*E+x*P+i*eta*x*(1-x)",
    }
    return FrozenPlusI0Path.from_payload(payload)


__all__ = [
    "BDKMixedSignPathTargetError",
    "GaussianQ",
    "H3_HELICITIES",
    "H4_HELICITIES",
    "INVARIANT_ORDER",
    "SOURCE",
    "ValidatedBDKPoint",
    "certify_bdk_function_path",
    "euclidean_constant_ratio_path",
    "evaluate_bdk_mixed_sign_path_target",
    "evaluate_bdk_mixed_sign_path_target_schemes",
    "transport_continuous_log_minus",
    "validate_bdk_point",
]
