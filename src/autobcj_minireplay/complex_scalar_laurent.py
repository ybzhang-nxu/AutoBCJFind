"""Answer-blind complex scalar Laurent evaluator for the five-point basis.

This module is deliberately narrower than an amplitude stage.  It evaluates
massless bubbles and one-mass boxes in QCDLoop's native ``rGamma``-divided
normalization, transports logarithms and dilogarithms along a frozen
Euclidean-to-``+i0`` path, and emits parseable Arb/Acb balls.  It does not read
an amplitude target, assemble an amplitude, or make any statement about the
shifted pentagon.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
import json
import math
import multiprocessing
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash
from .scalar_integrals import evaluate_scalar_integral, load_scalar_toolchain


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = ROOT / "specs/complex_scalar_laurent_5pt.yaml"
DEFAULT_WOLFRAM_SCRIPT = ROOT / "scripts/check_complex_scalar_laurent.wls"

STAGE_ID = "5pt-complex-scalar-laurent-v1"
NORMALIZATION_ID = "qcdloop_native_rGamma_divided"
VERIFIED_STATUS = "COMPLEX_SCALAR_LAURENT_SMOKE_VERIFIED"
DIAGNOSTIC_STATUS = "COMPLEX_SCALAR_LAURENT_DIAGNOSTIC_INCOMPLETE_CROSSCHECK"
READY_STATUS = "COMPLEX_SCALAR_LAURENT_READY_NOT_EXECUTED"

_RATIONAL_RE = re.compile(r"[+-]?\d+(?:/[1-9]\d*)?\Z")
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")


class ComplexScalarLaurentError(RuntimeError):
    """Raised when a path, branch chart, backend, or certificate fails closed."""


@dataclass(frozen=True)
class GaussianRational:
    """An exact element of Q(i), used only for frozen path coefficients."""

    real: Fraction
    imag: Fraction = Fraction(0)

    @classmethod
    def parse(cls, value: Any, *, where: str) -> "GaussianRational":
        if isinstance(value, bool):
            raise ComplexScalarLaurentError(f"{where} must be an exact rational")
        if isinstance(value, int):
            return cls(Fraction(value))
        if isinstance(value, str):
            return cls(_fraction(value, where=where))
        if isinstance(value, Mapping) and set(value) == {"re", "im"}:
            return cls(
                _fraction(value["re"], where=f"{where}.re"),
                _fraction(value["im"], where=f"{where}.im"),
            )
        raise ComplexScalarLaurentError(
            f"{where} must be an integer, rational string, or {{re,im}} object"
        )

    def as_payload(self) -> str | dict[str, str]:
        if self.imag == 0:
            return _fraction_text(self.real)
        return {"re": _fraction_text(self.real), "im": _fraction_text(self.imag)}


@dataclass(frozen=True)
class FrozenPlusI0Path:
    """Exact path ``(1-x)E+xP+i*eta*x*(1-x)``, with frozen ordering."""

    invariant_order: tuple[str, ...]
    euclidean_origin: Mapping[str, GaussianRational]
    endpoint: Mapping[str, GaussianRational]
    imaginary_lift_eta: Mapping[str, Fraction]
    path_id: str

    @classmethod
    def from_payload(cls, value: Mapping[str, Any]) -> "FrozenPlusI0Path":
        required = {
            "path_id",
            "invariant_order",
            "euclidean_origin",
            "endpoint",
            "imaginary_lift_eta",
            "formula",
        }
        if not isinstance(value, Mapping) or set(value) != required:
            raise ComplexScalarLaurentError("frozen path schema changed")
        order = tuple(value["invariant_order"])
        if not order or len(set(order)) != len(order) or any(
            not isinstance(name, str) or not name for name in order
        ):
            raise ComplexScalarLaurentError("invariant_order must be unique strings")
        if value["formula"] != "(1-x)*E+x*P+i*eta*x*(1-x)":
            raise ComplexScalarLaurentError("unsupported frozen path formula")

        def ordered_values(field: str) -> Sequence[Any]:
            raw = value[field]
            if not isinstance(raw, list) or len(raw) != len(order):
                raise ComplexScalarLaurentError(f"path.{field} must follow invariant_order")
            return raw

        origins = {
            name: GaussianRational.parse(raw, where=f"path.euclidean_origin.{name}")
            for name, raw in zip(order, ordered_values("euclidean_origin"), strict=True)
        }
        endpoints = {
            name: GaussianRational.parse(raw, where=f"path.endpoint.{name}")
            for name, raw in zip(order, ordered_values("endpoint"), strict=True)
        }
        eta = {
            name: _fraction(raw, where=f"path.imaginary_lift_eta.{name}")
            for name, raw in zip(
                order, ordered_values("imaginary_lift_eta"), strict=True
            )
        }
        path = cls(
            invariant_order=order,
            euclidean_origin=origins,
            endpoint=endpoints,
            imaginary_lift_eta=eta,
            path_id=str(value["path_id"]),
        )
        path.validate_lower_half_plane_chart()
        return path

    def as_payload(self) -> dict[str, Any]:
        return {
            "path_id": self.path_id,
            "invariant_order": list(self.invariant_order),
            "euclidean_origin": [
                self.euclidean_origin[name].as_payload() for name in self.invariant_order
            ],
            "endpoint": [self.endpoint[name].as_payload() for name in self.invariant_order],
            "imaginary_lift_eta": [
                _fraction_text(self.imaginary_lift_eta[name])
                for name in self.invariant_order
            ],
            "formula": "(1-x)*E+x*P+i*eta*x*(1-x)",
        }

    def validate_lower_half_plane_chart(self) -> None:
        if not self.path_id:
            raise ComplexScalarLaurentError("path_id must be nonempty")
        for name in self.invariant_order:
            origin = self.euclidean_origin[name]
            endpoint = self.endpoint[name]
            eta = self.imaginary_lift_eta[name]
            if origin.imag != 0 or origin.real >= 0:
                raise ComplexScalarLaurentError(
                    f"{name}: Euclidean anchor must be strictly negative real"
                )
            if endpoint.imag != 0:
                raise ComplexScalarLaurentError(
                    f"{name}: v1 scope supports real +i0 boundary endpoints only"
                )
            if endpoint.real == 0:
                raise ComplexScalarLaurentError(f"{name}: endpoint is singular")
            if eta <= 0:
                raise ComplexScalarLaurentError(
                    f"{name}: eta must be positive for the lower-half-plane log chart"
                )


@dataclass(frozen=True)
class ScalarJob:
    """One deterministically ordered bubble or one-mass-box request."""

    ordinal: int
    job_id: str
    topology: str
    invariant_names: tuple[str, ...]
    mu_squared: Fraction = Fraction(1)

    @classmethod
    def from_payload(cls, value: Mapping[str, Any]) -> "ScalarJob":
        required = {"ordinal", "job_id", "topology", "invariant_names", "mu_squared"}
        if not isinstance(value, Mapping) or set(value) != required:
            raise ComplexScalarLaurentError("scalar job schema changed")
        ordinal = value["ordinal"]
        if isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 0:
            raise ComplexScalarLaurentError("job ordinal must be a nonnegative integer")
        topology = value["topology"]
        names = tuple(value["invariant_names"])
        expected = {"bubble": 1, "one_mass_box": 3}
        if topology not in expected or len(names) != expected[topology]:
            raise ComplexScalarLaurentError("scalar job topology/arity changed")
        if any(not isinstance(name, str) or not name for name in names):
            raise ComplexScalarLaurentError("job invariant names must be strings")
        mu2 = _fraction(value["mu_squared"], where=f"jobs[{ordinal}].mu_squared")
        if mu2 <= 0:
            raise ComplexScalarLaurentError("mu_squared must be positive")
        return cls(ordinal, str(value["job_id"]), topology, names, mu2)

    def as_payload(self) -> dict[str, Any]:
        return {
            "ordinal": self.ordinal,
            "job_id": self.job_id,
            "topology": self.topology,
            "invariant_names": list(self.invariant_names),
            "mu_squared": _fraction_text(self.mu_squared),
        }


def _fraction(value: Any, *, where: str) -> Fraction:
    if isinstance(value, bool):
        raise ComplexScalarLaurentError(f"{where} must be an exact rational")
    if isinstance(value, int):
        return Fraction(value)
    if not isinstance(value, str) or _RATIONAL_RE.fullmatch(value.strip()) is None:
        raise ComplexScalarLaurentError(f"{where} must be an integer or a/b string")
    try:
        return Fraction(value.strip())
    except (ValueError, ZeroDivisionError) as exc:
        raise ComplexScalarLaurentError(f"{where} is not an exact rational") from exc


def _fraction_text(value: Fraction) -> str:
    return str(value.numerator) if value.denominator == 1 else (
        f"{value.numerator}/{value.denominator}"
    )


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ComplexScalarLaurentError(f"cannot load scalar StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise ComplexScalarLaurentError("scalar StageSpec must be a mapping")
    return json.loads(canonical_json_bytes(dict(parsed)).decode("utf-8"))


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    scientific = json.loads(canonical_json_bytes(dict(spec)).decode("utf-8"))
    scientific.pop("source_pins", None)
    return canonical_json_hash(scientific)


def source_pin_records(spec: Mapping[str, Any]) -> list[dict[str, str]]:
    pins = spec["source_pins"]
    records: list[dict[str, str]] = []
    for source_kind in ("module", "cli", "test", "wolfram", "documentation"):
        path = pins[f"{source_kind}_path"]
        digest = pins[f"{source_kind}_sha256"]
        records.append(
            {"source_kind": source_kind, "path": path, "sha256": digest}
        )
    return records


def validate_stage_spec(spec: Mapping[str, Any], *, allow_draft: bool = False) -> None:
    required = {
        "schema_version",
        "stage_id",
        "scope",
        "normalization_contract",
        "frozen_path",
        "smoke_jobs",
        "numerical_contract",
        "crosscheck_contract",
        "read_boundary",
        "claim_boundary",
        "source_pins",
    }
    if set(spec) != required:
        raise ComplexScalarLaurentError("scalar StageSpec root fields changed")
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("scope")
        != "bubble_and_one_mass_box_laurent_transport_smoke_only"
    ):
        raise ComplexScalarLaurentError("scalar StageSpec identity changed")
    if spec["normalization_contract"] != {
        "normalization_id": NORMALIZATION_ID,
        "dimension": "D=4-2*epsilon",
        "bubble_powers": [-1, 0, 1],
        "one_mass_box_powers": [-2, -1, 0],
        "mu_squared": "1",
        "box_argument_order": ["0", "0", "0", "M", "s", "t"],
    }:
        raise ComplexScalarLaurentError("normalization contract changed")
    path = FrozenPlusI0Path.from_payload(spec["frozen_path"])
    jobs = [ScalarJob.from_payload(row) for row in spec["smoke_jobs"]]
    if [job.ordinal for job in jobs] != list(range(len(jobs))):
        raise ComplexScalarLaurentError("smoke job ordinals must be dense and ordered")
    for job in jobs:
        if any(name not in path.invariant_order for name in job.invariant_names):
            raise ComplexScalarLaurentError(f"{job.job_id}: unknown invariant name")
    numerical = spec["numerical_contract"]
    if set(numerical) != {
        "backend",
        "backend_version",
        "primary_bits",
        "repeat_bits",
        "goal_bits",
        "minimum_relative_accuracy_bits",
        "depth_limit",
        "eval_limit",
        "process_start_method",
        "canonical_output_order",
    }:
        raise ComplexScalarLaurentError("numerical contract fields changed")
    if (
        numerical["backend"] != "python-flint-acb"
        or numerical["backend_version"] != "0.8.0"
        or numerical["primary_bits"] < 128
        or numerical["repeat_bits"] < numerical["primary_bits"]
        or numerical["goal_bits"] >= numerical["primary_bits"]
        or numerical["minimum_relative_accuracy_bits"] < 80
        or numerical["process_start_method"] != "spawn"
        or numerical["canonical_output_order"] != "ascending_job_ordinal"
    ):
        raise ComplexScalarLaurentError("numerical contract weakened")
    try:
        import flint
    except ImportError as exc:  # pragma: no cover - repository environment pins flint
        raise ComplexScalarLaurentError("python-flint is unavailable") from exc
    if flint.__version__ != numerical["backend_version"]:
        raise ComplexScalarLaurentError("python-flint runtime version changed")
    cross = spec["crosscheck_contract"]
    if (
        cross.get("qcdloop_backend") != "QCDLoop"
        or cross.get("qcdloop_version") != "2.1.0"
        or cross.get("qcdloop_precision") != "quadruple"
        or cross.get("qcdloop_relative_tolerance") != "1e-28"
        or cross.get("wolfram_minimum_version") != "14.2"
        or cross.get("wolfram_working_precision") < 70
        or cross.get("wolfram_absolute_tolerance") != "1e-40"
        or cross.get("wolfram_default_process_limit") != 2
        or cross.get("operational_override_must_not_change_scientific_hash")
        is not True
        or cross.get("mpmath_is_independent_certificate") is not False
    ):
        raise ComplexScalarLaurentError("crosscheck contract changed")
    boundary = spec["read_boundary"]
    if boundary != {
        "amplitude_target_read": False,
        "amplitude_assembled": False,
        "shifted_pentagon_evaluated": False,
        "P5_omission_claimed": False,
        "formal_artifact_write": False,
    }:
        raise ComplexScalarLaurentError("read boundary changed")
    claim = spec["claim_boundary"]
    if claim != {
        "full_smoke_authorized_status": VERIFIED_STATUS,
        "diagnostic_incomplete_status": DIAGNOSTIC_STATUS,
        "readiness_status": READY_STATUS,
        "all_required_crosschecks_required": True,
        "scalar_smoke_only": True,
        "complete_11MI_vector": False,
        "amplitude_claimed": False,
        "P5_claimed": False,
    }:
        raise ComplexScalarLaurentError("claim boundary changed")
    pins = spec["source_pins"]
    expected_pin_keys = {
        f"{kind}_{suffix}"
        for kind in ("module", "cli", "test", "wolfram", "documentation")
        for suffix in ("path", "sha256")
    }
    if set(pins) != expected_pin_keys:
        raise ComplexScalarLaurentError("source pin registry changed")
    for record in source_pin_records(spec):
        digest = record["sha256"]
        if digest == "DRAFT":
            if not allow_draft:
                raise ComplexScalarLaurentError(
                    f"{record['source_kind']} source pin remains DRAFT"
                )
            continue
        if _HASH_RE.fullmatch(digest) is None:
            raise ComplexScalarLaurentError("source pin must be a lowercase SHA-256")
        source = ROOT / record["path"]
        if not source.is_file() or _sha256_file(source) != digest:
            raise ComplexScalarLaurentError(
                f"live {record['source_kind']} source pin changed"
            )


def _sympy_path_expression(path: FrozenPlusI0Path, name: str, x: Any) -> Any:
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


def _nonzero_polynomial_record(expression: Any, *, label: str, x: Any) -> dict[str, Any]:
    import sympy as sp

    real = sp.Poly(sp.expand(sp.re(expression)), x, domain=sp.QQ)
    imag = sp.Poly(sp.expand(sp.im(expression)), x, domain=sp.QQ)
    raw_gcd = sp.gcd(real, imag)
    gcd = raw_gcd if raw_gcd.is_zero else raw_gcd.monic()
    endpoint0 = sp.expand(expression.subs(x, 0))
    endpoint1 = sp.expand(expression.subs(x, 1))
    gcd_degree = -1 if gcd.is_zero else int(gcd.degree())
    passed = gcd_degree == 0 and endpoint0 != 0 and endpoint1 != 0

    def coefficients(poly: Any) -> list[str]:
        return [str(value) for value in poly.all_coeffs()]

    return {
        "letter": label,
        "real_degree": int(real.degree()) if not real.is_zero else -1,
        "imaginary_degree": int(imag.degree()) if not imag.is_zero else -1,
        "real_coefficients_descending": coefficients(real),
        "imaginary_coefficients_descending": coefficients(imag),
        "gcd_degree": gcd_degree,
        "gcd_coefficients_descending": coefficients(gcd),
        "endpoint_x0_nonzero": endpoint0 != 0,
        "endpoint_x1_nonzero": endpoint1 != 0,
        "nonzero_on_closed_path": passed,
    }


def certify_job_path(path: FrozenPlusI0Path, job: ScalarJob) -> dict[str, Any]:
    """Give an exact Re/Im polynomial nonzero certificate for one job."""

    import sympy as sp

    path.validate_lower_half_plane_chart()
    x = sp.Symbol("x", real=True)
    if job.topology == "bubble":
        name = job.invariant_names[0]
        letters = {name: _sympy_path_expression(path, name, x)}
    else:
        s_name, t_name, m_name = job.invariant_names
        s = _sympy_path_expression(path, s_name, x)
        t = _sympy_path_expression(path, t_name, x)
        mass = _sympy_path_expression(path, m_name, x)
        letters = {
            s_name: s,
            t_name: t,
            m_name: mass,
            f"{m_name}-{s_name}": mass - s,
            f"{m_name}-{t_name}": mass - t,
        }
    records = [
        _nonzero_polynomial_record(expression, label=label, x=x)
        for label, expression in letters.items()
    ]
    if not all(record["nonzero_on_closed_path"] for record in records):
        failed = [record["letter"] for record in records if not record["nonzero_on_closed_path"]]
        raise ComplexScalarLaurentError(
            f"{job.job_id}: scalar path hits a singular letter: {failed}"
        )
    core = {
        "path_id": path.path_id,
        "job_id": job.job_id,
        "method": "exact_Re_Im_Q_polynomial_gcd_degree_zero_and_nonzero_endpoints",
        "lower_half_plane_log_chart": "Log(i*(-a)/mu2)-i*pi/2",
        "records": records,
        "all_required_letters_nonzero": True,
    }
    return {**core, "certificate_sha256": canonical_json_hash(core)}


def _flint_imports() -> tuple[Any, Any, Any]:
    try:
        from flint import acb, arb, ctx
    except ImportError as exc:  # pragma: no cover - repository environment pins flint
        raise ComplexScalarLaurentError("python-flint is required") from exc
    return acb, arb, ctx


def _acb_rational(value: GaussianRational) -> Any:
    acb, _arb, _ctx = _flint_imports()
    real = acb(value.real.numerator) / value.real.denominator
    imag = acb(value.imag.numerator) / value.imag.denominator
    return real + acb(0, 1) * imag


def _acb_fraction(value: Fraction) -> Any:
    acb, _arb, _ctx = _flint_imports()
    return acb(value.numerator) / value.denominator


def _path_value(path: FrozenPlusI0Path, name: str, x: Any) -> Any:
    acb, _arb, _ctx = _flint_imports()
    one = acb(1)
    origin = _acb_rational(path.euclidean_origin[name])
    endpoint = _acb_rational(path.endpoint[name])
    eta = _acb_fraction(path.imaginary_lift_eta[name])
    return (one - x) * origin + x * endpoint + acb(0, 1) * eta * x * (one - x)


def _path_derivative(path: FrozenPlusI0Path, name: str, x: Any) -> Any:
    acb, _arb, _ctx = _flint_imports()
    origin = _acb_rational(path.euclidean_origin[name])
    endpoint = _acb_rational(path.endpoint[name])
    eta = _acb_fraction(path.imaginary_lift_eta[name])
    return endpoint - origin + acb(0, 1) * eta * (1 - 2 * x)


def _continued_log_minus(
    path: FrozenPlusI0Path,
    name: str,
    x: Any,
    *,
    mu_squared: Fraction,
    analytic: bool,
) -> Any:
    acb, arb, _ctx = _flint_imports()
    argument = acb(0, 1) * (-_path_value(path, name, x)) / _acb_fraction(mu_squared)
    return argument.log(analytic=analytic) - acb(0, 1) * arb.pi() / 2


def transport_dilog(
    path: FrozenPlusI0Path,
    *,
    channel_name: str,
    mass_name: str,
    mu_squared: Fraction = Fraction(1),
    bits: int = 192,
    goal_bits: int = 150,
    depth_limit: int = 40,
    eval_limit: int = 200_000,
) -> tuple[Any, dict[str, Any]]:
    """Transport ``Li2(1-M/s)`` without evaluating a cut-dependent endpoint."""

    acb, arb, ctx = _flint_imports()
    if bits < 64 or not 32 <= goal_bits < bits:
        raise ComplexScalarLaurentError("invalid FLINT precision/goal")
    calls = {"total": 0, "analytic": 0}
    with ctx.workprec(bits):
        one = acb(1)

        def z(x: Any) -> Any:
            return one - _path_value(path, mass_name, x) / _path_value(
                path, channel_name, x
            )

        def zprime(x: Any) -> Any:
            channel = _path_value(path, channel_name, x)
            mass = _path_value(path, mass_name, x)
            return -(
                _path_derivative(path, mass_name, x) * channel
                - mass * _path_derivative(path, channel_name, x)
            ) / (channel * channel)

        def integrand(x: Any, analytic: bool) -> Any:
            calls["total"] += 1
            calls["analytic"] += int(bool(analytic))
            log_ratio = _continued_log_minus(
                path,
                mass_name,
                x,
                mu_squared=mu_squared,
                analytic=analytic,
            ) - _continued_log_minus(
                path,
                channel_name,
                x,
                mu_squared=mu_squared,
                analytic=analytic,
            )
            return -log_ratio * zprime(x) / z(x)

        anchor = z(acb(0)).polylog(2)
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
            raise ComplexScalarLaurentError(
                f"dilog transport failed for {mass_name}/{channel_name}: {exc}"
            ) from exc
        transported = anchor + integral
        if not transported.is_finite():
            raise ComplexScalarLaurentError("dilog transport returned a non-finite ball")
        metadata = {
            "argument": f"1-{mass_name}/{channel_name}",
            "anchor": "principal_Li2_at_strictly_Euclidean_x0",
            "transport_equation": "Li2(z1)=Li2(z0)-integral(Log(M/s)*zprime/z,0,1)",
            "working_bits": bits,
            "goal_bits": goal_bits,
            "depth_limit": depth_limit,
            "eval_limit": eval_limit,
            "callback_count": calls["total"],
            "analytic_callback_count": calls["analytic"],
            "analytic_flag_forwarded_to_rotated_log": calls["analytic"] > 0,
        }
        return transported, metadata


def evaluate_bubble(
    path: FrozenPlusI0Path,
    job: ScalarJob,
    *,
    bits: int,
) -> dict[str, Any]:
    """Evaluate a massless bubble through epsilon^1."""

    if job.topology != "bubble":
        raise ComplexScalarLaurentError("evaluate_bubble received a non-bubble job")
    acb, _arb, ctx = _flint_imports()
    with ctx.workprec(bits):
        name = job.invariant_names[0]
        log_s = _continued_log_minus(
            path, name, acb(1), mu_squared=job.mu_squared, analytic=False
        )
        coefficients = {
            -1: acb(1),
            0: 2 - log_s,
            1: 4 - 2 * log_s + log_s * log_s / 2,
        }
        if any(not value.is_finite() for value in coefficients.values()):
            raise ComplexScalarLaurentError("bubble returned a non-finite ball")
        return {
            "coefficients": coefficients,
            "formula": "exp(-epsilon*L_s)/(epsilon*(1-2*epsilon))",
            "transport_records": [],
        }


def evaluate_one_mass_box(
    path: FrozenPlusI0Path,
    job: ScalarJob,
    *,
    bits: int,
    goal_bits: int,
    depth_limit: int,
    eval_limit: int,
) -> dict[str, Any]:
    """Evaluate a one-mass box through epsilon^0."""

    if job.topology != "one_mass_box":
        raise ComplexScalarLaurentError("evaluate_one_mass_box received another topology")
    acb, arb, ctx = _flint_imports()
    s_name, t_name, mass_name = job.invariant_names
    with ctx.workprec(bits):
        dilog_s, record_s = transport_dilog(
            path,
            channel_name=s_name,
            mass_name=mass_name,
            mu_squared=job.mu_squared,
            bits=bits,
            goal_bits=goal_bits,
            depth_limit=depth_limit,
            eval_limit=eval_limit,
        )
        dilog_t, record_t = transport_dilog(
            path,
            channel_name=t_name,
            mass_name=mass_name,
            mu_squared=job.mu_squared,
            bits=bits,
            goal_bits=goal_bits,
            depth_limit=depth_limit,
            eval_limit=eval_limit,
        )
        endpoint = acb(1)
        s = _path_value(path, s_name, endpoint)
        t = _path_value(path, t_name, endpoint)
        log_s = _continued_log_minus(
            path, s_name, endpoint, mu_squared=job.mu_squared, analytic=False
        )
        log_t = _continued_log_minus(
            path, t_name, endpoint, mu_squared=job.mu_squared, analytic=False
        )
        log_m = _continued_log_minus(
            path, mass_name, endpoint, mu_squared=job.mu_squared, analytic=False
        )
        scale = 2 / (s * t)
        finite_bracket = (
            log_s * log_t
            - log_m * log_m / 2
            - dilog_s
            - dilog_t
            - arb.pi() * arb.pi() / 6
        )
        coefficients = {
            -2: scale,
            -1: scale * (log_m - log_s - log_t),
            0: scale * finite_bracket,
        }
        if any(not value.is_finite() for value in coefficients.values()):
            raise ComplexScalarLaurentError("one-mass box returned a non-finite ball")
        return {
            "coefficients": coefficients,
            "formula": (
                "2/(s*t)*(epsilon^-2+(L_M-L_s-L_t)*epsilon^-1+"
                "L_s*L_t-L_M^2/2-Li2(1-M/s)-Li2(1-M/t)-pi^2/6)"
            ),
            "transport_records": [record_s, record_t],
        }


def _arb_payload(value: Any, *, digits: int) -> dict[str, Any]:
    return {
        "ball": value.str(digits, radius=True, more=True),
        "midpoint": value.mid().str(digits, radius=False, more=True),
        "radius": value.rad().str(digits, radius=False, more=True),
        "relative_accuracy_bits": int(value.rel_accuracy_bits()),
    }


def serialize_acb(value: Any, *, bits: int) -> dict[str, Any]:
    """Serialize an Acb rectangle into parseable real and imaginary Arb balls."""

    digits = max(24, math.ceil(bits * math.log10(2)) + 8)
    return {
        "encoding": "python_flint_acb_real_imag_arb_v1",
        "working_bits": bits,
        "real": _arb_payload(value.real, digits=digits),
        "imag": _arb_payload(value.imag, digits=digits),
        "relative_accuracy_bits": int(value.rel_accuracy_bits()),
    }


def evaluate_job(
    path: FrozenPlusI0Path,
    job: ScalarJob,
    *,
    bits: int,
    goal_bits: int,
    minimum_relative_accuracy_bits: int,
    depth_limit: int,
    eval_limit: int,
) -> dict[str, Any]:
    certificate = certify_job_path(path, job)
    if job.topology == "bubble":
        evaluated = evaluate_bubble(path, job, bits=bits)
    else:
        evaluated = evaluate_one_mass_box(
            path,
            job,
            bits=bits,
            goal_bits=goal_bits,
            depth_limit=depth_limit,
            eval_limit=eval_limit,
        )
    coefficients = {
        str(power): serialize_acb(value, bits=bits)
        for power, value in sorted(evaluated["coefficients"].items())
    }
    minimum_observed = min(
        payload["relative_accuracy_bits"] for payload in coefficients.values()
    )
    if minimum_observed < minimum_relative_accuracy_bits:
        raise ComplexScalarLaurentError(
            f"{job.job_id}: only {minimum_observed} reliable bits; "
            f"required {minimum_relative_accuracy_bits}"
        )
    core = {
        "ordinal": job.ordinal,
        "job_id": job.job_id,
        "topology": job.topology,
        "invariant_names": list(job.invariant_names),
        "mu_squared": _fraction_text(job.mu_squared),
        "normalization_id": NORMALIZATION_ID,
        "formula": evaluated["formula"],
        "path_certificate": certificate,
        "transport_records": evaluated["transport_records"],
        "laurent_coefficients": coefficients,
        "minimum_relative_accuracy_bits": minimum_observed,
    }
    return {**core, "evaluation_sha256": canonical_json_hash(core)}


def _evaluate_job_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    path = FrozenPlusI0Path.from_payload(payload["path"])
    job = ScalarJob.from_payload(payload["job"])
    return evaluate_job(
        path,
        job,
        bits=int(payload["bits"]),
        goal_bits=int(payload["goal_bits"]),
        minimum_relative_accuracy_bits=int(payload["minimum_relative_accuracy_bits"]),
        depth_limit=int(payload["depth_limit"]),
        eval_limit=int(payload["eval_limit"]),
    )


def evaluate_jobs(
    path: FrozenPlusI0Path,
    jobs: Sequence[ScalarJob],
    *,
    bits: int,
    goal_bits: int,
    minimum_relative_accuracy_bits: int,
    depth_limit: int,
    eval_limit: int,
    max_workers: int = 1,
) -> list[dict[str, Any]]:
    """Evaluate jobs concurrently, then restore canonical ordinal order."""

    if len({job.ordinal for job in jobs}) != len(jobs):
        raise ComplexScalarLaurentError("job ordinals must be unique")
    payloads = [
        {
            "path": path.as_payload(),
            "job": job.as_payload(),
            "bits": bits,
            "goal_bits": goal_bits,
            "minimum_relative_accuracy_bits": minimum_relative_accuracy_bits,
            "depth_limit": depth_limit,
            "eval_limit": eval_limit,
        }
        for job in jobs
    ]
    if max_workers == 1:
        output = [_evaluate_job_payload(payload) for payload in payloads]
    else:
        if max_workers < 1:
            raise ComplexScalarLaurentError("max_workers must be positive")
        context = multiprocessing.get_context("spawn")
        output = []
        with ProcessPoolExecutor(max_workers=max_workers, mp_context=context) as pool:
            futures = [pool.submit(_evaluate_job_payload, payload) for payload in payloads]
            for future in as_completed(futures):
                output.append(future.result())
    output.sort(key=lambda row: row["ordinal"])
    if [row["ordinal"] for row in output] != sorted(job.ordinal for job in jobs):
        raise ComplexScalarLaurentError("parallel scalar output order changed")
    return output


def _decimal_fraction(value: Fraction) -> str:
    with localcontext() as context:
        context.prec = 90
        return str(Decimal(value.numerator) / Decimal(value.denominator))


def _endpoint_real(path: FrozenPlusI0Path, name: str) -> Fraction:
    value = path.endpoint[name]
    if value.imag != 0:
        raise ComplexScalarLaurentError("QCDLoop crosscheck requires a real endpoint")
    return value.real


def _mpmath_complex_from_result(result: Mapping[str, Any]) -> Any:
    try:
        import mpmath as mp
    except ImportError as exc:  # pragma: no cover
        raise ComplexScalarLaurentError("mpmath is required for backend residuals") from exc
    return mp.mpc(
        result["real"]["midpoint"],
        result["imag"]["midpoint"],
    )


def qcdloop_crosscheck(
    path: FrozenPlusI0Path,
    job: ScalarJob,
    evaluation: Mapping[str, Any],
    *,
    relative_tolerance: str = "1e-28",
    precision: str = "quadruple",
) -> dict[str, Any]:
    """Compare real-boundary slots available from the pinned QCDLoop adapter."""

    import mpmath as mp

    mp.mp.dps = 80
    if job.topology == "bubble":
        invariant = _endpoint_real(path, job.invariant_names[0])
        backend = evaluate_scalar_integral(
            "bubble",
            mu_R_squared=_decimal_fraction(job.mu_squared),
            masses_squared=("0", "0"),
            invariants=(_decimal_fraction(invariant),),
            precision=precision,
        )
        powers = (-1, 0)
    else:
        s_name, t_name, mass_name = job.invariant_names
        s = _endpoint_real(path, s_name)
        t = _endpoint_real(path, t_name)
        mass = _endpoint_real(path, mass_name)
        backend = evaluate_scalar_integral(
            "box",
            mu_R_squared=_decimal_fraction(job.mu_squared),
            masses_squared=("0", "0", "0", "0"),
            invariants=(
                "0",
                "0",
                "0",
                _decimal_fraction(mass),
                _decimal_fraction(s),
                _decimal_fraction(t),
            ),
            precision=precision,
        )
        powers = (-2, -1, 0)
    tolerance = mp.mpf(relative_tolerance)
    rows = []
    for power in powers:
        analytic = _mpmath_complex_from_result(
            evaluation["laurent_coefficients"][str(power)]
        )
        observed_raw = backend.coefficient(power)
        observed = mp.mpc(str(observed_raw.real), str(observed_raw.imag))
        residual = abs(analytic - observed)
        threshold = tolerance * (1 + abs(analytic))
        rows.append(
            {
                "epsilon_power": power,
                "absolute_residual": mp.nstr(residual, 50),
                "allowed_residual": mp.nstr(threshold, 50),
                "passed": residual <= threshold,
            }
        )
    if not all(row["passed"] for row in rows):
        raise ComplexScalarLaurentError(f"{job.job_id}: QCDLoop crosscheck failed")
    return {
        "job_id": job.job_id,
        "backend": backend.backend,
        "backend_version": backend.backend_version,
        "precision": precision,
        "normalization_id": backend.normalization_id,
        "relative_tolerance": relative_tolerance,
        "compared_powers": list(powers),
        "bubble_epsilon1_not_returned_by_qcdloop": job.topology == "bubble",
        "rows": rows,
        "passed": True,
    }


def _wolfram_number(value: str) -> Any:
    import mpmath as mp

    cleaned = re.sub(r"`[0-9.]*", "", value.strip()).replace("*^", "e")
    return mp.mpf(cleaned)


def run_wolfram_checker(
    path: FrozenPlusI0Path,
    jobs: Sequence[ScalarJob],
    *,
    script_path: str | Path = DEFAULT_WOLFRAM_SCRIPT,
    working_precision: int = 90,
    accuracy_goal: int = 55,
    timeout: float = 120.0,
    executable: str | None = None,
) -> dict[str, Any]:
    """Run the independent Wolfram implementation on the same frozen jobs."""

    program = executable or shutil.which("wolframscript")
    if not program:
        raise ComplexScalarLaurentError("wolframscript is not installed")
    request = {
        "schema_version": 1,
        "working_precision": working_precision,
        "accuracy_goal": accuracy_goal,
        "path": path.as_payload(),
        "jobs": [job.as_payload() for job in jobs],
    }
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".json", delete=False
        ) as handle:
            json.dump(request, handle, sort_keys=True, separators=(",", ":"))
            handle.write("\n")
            temporary_name = handle.name
        completed = subprocess.run(
            [str(program), "-file", str(script_path), temporary_name],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    finally:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)
    if completed.returncode != 0:
        raise ComplexScalarLaurentError(
            f"Wolfram checker failed with exit {completed.returncode}: "
            f"{completed.stderr.strip()}"
        )
    document = None
    for line in reversed(completed.stdout.splitlines()):
        candidate = line.strip()
        if candidate.startswith("{"):
            document = json.loads(candidate)
            break
    if not isinstance(document, Mapping) or document.get("ok") is not True:
        raise ComplexScalarLaurentError("Wolfram checker emitted no successful JSON result")
    return dict(document)


def wolfram_crosscheck(
    evaluations: Sequence[Mapping[str, Any]],
    wolfram: Mapping[str, Any],
    *,
    absolute_tolerance: str = "1e-40",
    minimum_version: str = "14.2",
) -> dict[str, Any]:
    """Compare Wolfram centers with the independently evaluated FLINT balls."""

    import mpmath as mp

    mp.mp.dps = 100
    observed_version = str(wolfram.get("backend_version", ""))
    version_match = re.search(r"(\d+)\.(\d+)", observed_version)
    required_match = re.fullmatch(r"(\d+)\.(\d+)", minimum_version)
    if version_match is None or required_match is None or (
        int(version_match.group(1)), int(version_match.group(2))
    ) < (int(required_match.group(1)), int(required_match.group(2))):
        raise ComplexScalarLaurentError("Wolfram runtime version is below the pin")
    if wolfram.get("process_limit") != 2 or wolfram.get(
        "parallel_subkernels_started"
    ) != 0:
        raise ComplexScalarLaurentError("Wolfram process-limit contract changed")
    by_id = {row["job_id"]: row for row in wolfram.get("jobs", [])}
    tolerance = mp.mpf(absolute_tolerance)
    rows = []
    for evaluation in evaluations:
        job_id = evaluation["job_id"]
        if job_id not in by_id:
            raise ComplexScalarLaurentError(f"Wolfram result lacks {job_id}")
        observed = by_id[job_id]["laurent_coefficients"]
        for power, flint_payload in evaluation["laurent_coefficients"].items():
            if power not in observed:
                raise ComplexScalarLaurentError(
                    f"Wolfram result lacks {job_id} epsilon^{power}"
                )
            flint_value = _mpmath_complex_from_result(flint_payload)
            wolfram_value = mp.mpc(
                _wolfram_number(observed[power]["re"]),
                _wolfram_number(observed[power]["im"]),
            )
            residual = abs(flint_value - wolfram_value)
            threshold = tolerance * (1 + abs(flint_value))
            row = {
                "job_id": job_id,
                "epsilon_power": int(power),
                "absolute_residual": mp.nstr(residual, 60),
                "allowed_residual": mp.nstr(threshold, 60),
                "passed": residual <= threshold,
            }
            rows.append(row)
    if not all(row["passed"] for row in rows):
        raise ComplexScalarLaurentError("Wolfram/FLINT crosscheck failed")
    return {
        "backend": wolfram.get("backend"),
        "backend_version": wolfram.get("backend_version"),
        "minimum_version": minimum_version,
        "process_limit": 2,
        "absolute_tolerance": absolute_tolerance,
        "rows": rows,
        "passed": True,
    }


def build_smoke_certificate(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
    *,
    max_workers: int = 1,
    include_qcdloop: bool = True,
    include_wolfram: bool = True,
    allow_draft: bool = False,
) -> dict[str, Any]:
    """Build a small, reproducible, no-store scalar certificate."""

    started_wall = time.perf_counter()
    started_cpu = time.process_time()
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec, allow_draft=allow_draft)
    all_required_crosschecks_executed = include_qcdloop and include_wolfram
    registered_source_pins_enforced = not allow_draft
    full_verification_conditions_satisfied = (
        all_required_crosschecks_executed and registered_source_pins_enforced
    )
    status = VERIFIED_STATUS if full_verification_conditions_satisfied else (
        DIAGNOSTIC_STATUS
    )
    diagnostic_reasons = []
    if not include_qcdloop:
        diagnostic_reasons.append("QCDLOOP_CROSSCHECK_NOT_EXECUTED")
    if not include_wolfram:
        diagnostic_reasons.append("WOLFRAM_CROSSCHECK_NOT_EXECUTED")
    if allow_draft:
        diagnostic_reasons.append("DRAFT_SOURCE_PINS_ALLOWED")
    path = FrozenPlusI0Path.from_payload(spec["frozen_path"])
    jobs = [ScalarJob.from_payload(row) for row in spec["smoke_jobs"]]
    numerical = spec["numerical_contract"]
    primary = evaluate_jobs(
        path,
        jobs,
        bits=numerical["primary_bits"],
        goal_bits=numerical["goal_bits"],
        minimum_relative_accuracy_bits=numerical["minimum_relative_accuracy_bits"],
        depth_limit=numerical["depth_limit"],
        eval_limit=numerical["eval_limit"],
        max_workers=max_workers,
    )
    repeat = evaluate_jobs(
        path,
        jobs,
        bits=numerical["repeat_bits"],
        goal_bits=numerical["goal_bits"],
        minimum_relative_accuracy_bits=numerical["minimum_relative_accuracy_bits"],
        depth_limit=numerical["depth_limit"],
        eval_limit=numerical["eval_limit"],
        max_workers=max_workers,
    )
    repeat_consistency = []
    for left, right in zip(primary, repeat, strict=True):
        if left["job_id"] != right["job_id"]:
            raise ComplexScalarLaurentError("repeat precision job order changed")
        for power in left["laurent_coefficients"]:
            import mpmath as mp

            mp.mp.dps = 100
            a = _mpmath_complex_from_result(left["laurent_coefficients"][power])
            b = _mpmath_complex_from_result(right["laurent_coefficients"][power])
            radius = max(
                mp.mpf(left["laurent_coefficients"][power][part]["radius"])
                for part in ("real", "imag")
            ) + max(
                mp.mpf(right["laurent_coefficients"][power][part]["radius"])
                for part in ("real", "imag")
            )
            passed = abs(a - b) <= 2 * radius
            repeat_consistency.append(
                {
                    "job_id": left["job_id"],
                    "epsilon_power": int(power),
                    "midpoint_residual": mp.nstr(abs(a - b), 50),
                    "combined_rectangle_radius_bound": mp.nstr(2 * radius, 50),
                    "passed": passed,
                }
            )
    if not all(row["passed"] for row in repeat_consistency):
        raise ComplexScalarLaurentError("primary/repeat FLINT balls do not overlap")

    cross_spec = spec["crosscheck_contract"]
    qcdloop = []
    if include_qcdloop:
        qcdloop = [
            qcdloop_crosscheck(
                path,
                job,
                evaluation,
                relative_tolerance=cross_spec["qcdloop_relative_tolerance"],
                precision=cross_spec["qcdloop_precision"],
            )
            for job, evaluation in zip(jobs, repeat, strict=True)
        ]
    wolfram_raw = None
    wolfram = None
    if include_wolfram:
        wolfram_raw = run_wolfram_checker(
            path,
            jobs,
            working_precision=cross_spec["wolfram_working_precision"],
            accuracy_goal=cross_spec["wolfram_accuracy_goal"],
        )
        wolfram = wolfram_crosscheck(
            repeat,
            wolfram_raw,
            absolute_tolerance=cross_spec["wolfram_absolute_tolerance"],
            minimum_version=cross_spec["wolfram_minimum_version"],
        )
    records = source_pin_records(spec)
    scientific = {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": status,
        "stage_spec_sha256": stage_spec_hash(spec),
        "source_pin_records": records,
        "source_pin_root_sha256": canonical_json_hash(records),
        "path": path.as_payload(),
        "ordered_primary_evaluations": primary,
        "ordered_repeat_evaluations": repeat,
        "primary_repeat_consistency": repeat_consistency,
        "qcdloop_crosschecks": qcdloop,
        "wolfram_crosscheck": wolfram,
        "crosscheck_execution": {
            "flint_primary_and_repeat_executed": True,
            "qcdloop_executed": include_qcdloop,
            "wolfram_executed": include_wolfram,
            "all_required_crosschecks_executed": all_required_crosschecks_executed,
            "registered_source_pins_enforced": registered_source_pins_enforced,
            "full_verification_conditions_satisfied": (
                full_verification_conditions_satisfied
            ),
            "diagnostic_reasons": diagnostic_reasons,
        },
        "canonical_parallel_output_order": [row["ordinal"] for row in primary],
        "claim_boundary": {
            "status": status,
            "scalar_smoke_only": True,
            "smoke_executed": True,
            "all_required_crosschecks_executed": all_required_crosschecks_executed,
            "registered_source_pins_enforced": registered_source_pins_enforced,
            "full_smoke_verified": full_verification_conditions_satisfied,
            "diagnostic_reasons": diagnostic_reasons,
            "amplitude_target_read": False,
            "amplitude_assembled": False,
            "shifted_pentagon_evaluated": False,
            "P5_omission_claimed": False,
            "formal_artifact_write": False,
        },
    }
    certificate_hash = canonical_json_hash(scientific)
    return {
        "ok": full_verification_conditions_satisfied,
        "status": status,
        "mode": "NO_STORE_COMPLEX_SCALAR_LAURENT_SMOKE",
        "certificate_sha256": certificate_hash,
        "certificate": scientific,
        "artifact_write_count": 0,
        "wall_seconds": round(time.perf_counter() - started_wall, 6),
        "parent_process_cpu_seconds": round(time.process_time() - started_cpu, 6),
        "max_workers": max_workers,
    }


def readiness(spec_path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec = load_stage_spec(spec_path)
    validate_stage_spec(spec)
    config = load_scalar_toolchain()
    import flint

    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": READY_STATUS,
        "smoke_executed": False,
        "all_required_crosschecks_executed": False,
        "stage_spec_sha256": stage_spec_hash(spec),
        "source_pin_root_sha256": canonical_json_hash(source_pin_records(spec)),
        "python_flint_version": flint.__version__,
        "wolfram_kernel": shutil.which("WolframKernel"),
        "qcdloop_version": config["library"]["version"],
        "formal_artifact_write": False,
        "amplitude_target_read": False,
    }


__all__ = [
    "ComplexScalarLaurentError",
    "DEFAULT_SPEC_PATH",
    "DEFAULT_WOLFRAM_SCRIPT",
    "DIAGNOSTIC_STATUS",
    "FrozenPlusI0Path",
    "GaussianRational",
    "NORMALIZATION_ID",
    "READY_STATUS",
    "STAGE_ID",
    "ScalarJob",
    "VERIFIED_STATUS",
    "build_smoke_certificate",
    "certify_job_path",
    "evaluate_bubble",
    "evaluate_job",
    "evaluate_jobs",
    "evaluate_one_mass_box",
    "load_stage_spec",
    "qcdloop_crosscheck",
    "readiness",
    "run_wolfram_checker",
    "serialize_acb",
    "source_pin_records",
    "stage_spec_hash",
    "transport_dilog",
    "validate_stage_spec",
    "wolfram_crosscheck",
]
