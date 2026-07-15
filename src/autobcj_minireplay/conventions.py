"""Immutable five-point convention and literature-source specification.

The YAML file is the declarative source of truth.  This module deliberately keeps
the renormalization and scheme bridges in :class:`fractions.Fraction` arithmetic:
no floating-point or computer-algebra dependency is needed to audit their signs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType
from typing import Any, Mapping, Sequence

try:
    import yaml
except Exception:  # pragma: no cover - PyYAML is a project dependency.
    yaml = None


SCALAR_LIBRARY_BLOCKED = "BLOCKED_NOT_CONFIGURED"


class ConventionSpecError(ValueError):
    """Raised when a convention/source declaration is incomplete or inconsistent."""


_TOP_LEVEL_KEYS = {
    "schema_version",
    "spec_id",
    "metric",
    "color",
    "stripping",
    "dimensional_regularization",
    "parity",
    "spinors",
    "routing",
    "analytic_continuation",
    "coefficient_field",
    "scalar_integral_library",
    "sources",
}

_PINNED_SOURCE_DATA = {
    "cao-he-zhang-zhu-forward-limit": {
        "arxiv": "2509.25129",
        "version": "v1",
        "source_url": "https://arxiv.org/pdf/2509.25129v1",
        "pdf_sha256": "69c3d1fafe31e77695982f78175785079919fc2527b3993792f924ff4685a220",
        "required_equations": {"(B1)", "(B2)", "(B3)", "(B4)", "(B5)", "(B6)"},
        "renormalization_status": "integrand_level_not_applicable",
        "target_convention": "integrand_level",
    },
    "giele-zanderighi-gluonic": {
        "arxiv": "0805.2152",
        "version": "v2",
        "source_url": "https://arxiv.org/pdf/0805.2152v2",
        "pdf_sha256": "8eb33f33b88e0f0801927131d4535b1aea076c55a47dcbaa6d2ba409ab9e6699",
        "required_equations": {"(3.2)", "(3.3)", "(3.4)"},
        "renormalization_status": "unrenormalized",
        "target_convention": "bare_FDH",
    },
    "bern-dixon-kosower-five-gluon": {
        "arxiv": "hep-ph/9302280",
        "version": "v1",
        "source_url": "https://arxiv.org/pdf/hep-ph/9302280v1",
        "pdf_sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
        "required_equations": {"(4)", "(6)", "(7)", "(8)", "(9)", "(10)"},
        "renormalization_status": "MSbar_renormalized",
        "target_convention": "MSbar_renormalized",
    },
    "bern-dixon-kosower-dimensional-recurrence": {
        "arxiv": "hep-ph/9212308",
        "version": "v1",
        "source_url": "https://arxiv.org/pdf/hep-ph/9212308v1",
        "pdf_sha256": "065d5ddb0bca8c3b1bf18bb925dc6e753e022b0a6e7e334c166761c52283fa05",
        "required_equations": {
            "(4)",
            "(6)",
            "(7)",
            "(8)",
            "(9)",
            "(14)",
            "(15)",
            "(16)",
            "(17)",
            "(18)",
            "(19)",
        },
        "renormalization_status": "integral_level_not_applicable",
        "target_convention": "BDK_Feynman_parameter_normalization",
    },
}

_SOURCE_KEYS = {
    "source_id",
    "arxiv",
    "version",
    "source_url",
    "title",
    "pdf_sha256",
    "equation_refs",
    "role",
    "renormalization_status",
    "target_convention",
}

_HEX_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_RATIONAL = re.compile(r"-?(?:0|[1-9][0-9]*)(?:/[1-9][0-9]*)?\Z")


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ConventionSpecError(f"{label} must be a mapping")
    if any(not isinstance(key, str) for key in value):
        raise ConventionSpecError(f"{label} keys must be strings")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise ConventionSpecError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    actual = set(value)
    missing = sorted(expected - actual)
    extra = sorted(actual - expected)
    if missing or extra:
        raise ConventionSpecError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _expect(value: Mapping[str, Any], key: str, expected: Any, label: str) -> None:
    if value.get(key) != expected:
        raise ConventionSpecError(
            f"{label}.{key} must be {expected!r}, got {value.get(key)!r}"
        )


def _nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConventionSpecError(f"{label} must be a non-empty string")
    return value


def _validate_exact_tree(value: Any, label: str = "spec") -> None:
    """Reject non-portable and inexact YAML values, especially floats."""

    if value is None or isinstance(value, str):
        return
    if isinstance(value, bool):
        return
    if isinstance(value, int):
        return
    if isinstance(value, Mapping):
        for key, child in value.items():
            if not isinstance(key, str):
                raise ConventionSpecError(f"{label} contains a non-string key")
            _validate_exact_tree(child, f"{label}.{key}")
        return
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for index, child in enumerate(value):
            _validate_exact_tree(child, f"{label}[{index}]")
        return
    raise ConventionSpecError(
        f"{label} contains unsupported or inexact value {value!r} "
        f"of type {type(value).__name__}"
    )


def _validate_scalar_library(section: Mapping[str, Any]) -> None:
    expected = {
        "status",
        "package",
        "version",
        "normalization",
        "validation_certificate_sha256",
        "verification",
        "blocker",
    }
    _exact_keys(section, expected, "scalar_integral_library")
    status = section["status"]
    if status == SCALAR_LIBRARY_BLOCKED:
        for key in (
            "package",
            "version",
            "normalization",
            "validation_certificate_sha256",
        ):
            if section[key] is not None:
                raise ConventionSpecError(
                    f"blocked scalar library must leave {key} null"
                )
        _expect(section, "verification", "NOT_RUN", "scalar_integral_library")
        _nonempty_string(section["blocker"], "scalar_integral_library.blocker")
        return

    if status not in {"CONFIGURED_UNVERIFIED", "VERIFIED"}:
        raise ConventionSpecError(f"unknown scalar-integral-library status {status!r}")
    for key in ("package", "version", "normalization"):
        _nonempty_string(section[key], f"scalar_integral_library.{key}")
    if section["blocker"] is not None:
        raise ConventionSpecError("configured scalar library must have blocker: null")
    certificate = section["validation_certificate_sha256"]
    if status == "CONFIGURED_UNVERIFIED":
        if certificate is not None or section["verification"] != "NOT_RUN":
            raise ConventionSpecError(
                "CONFIGURED_UNVERIFIED cannot carry a passing certificate"
            )
    elif not isinstance(certificate, str) or not _HEX_SHA256.fullmatch(certificate):
        raise ConventionSpecError("VERIFIED scalar library needs a SHA-256 certificate")
    elif section["verification"] != "PASSED":
        raise ConventionSpecError("VERIFIED scalar library requires verification: PASSED")


def _validate_sources(sources_value: Any) -> None:
    sources = _sequence(sources_value, "sources")
    by_id: dict[str, Mapping[str, Any]] = {}
    for index, value in enumerate(sources):
        source = _mapping(value, f"sources[{index}]")
        _exact_keys(source, _SOURCE_KEYS, f"sources[{index}]")
        source_id = _nonempty_string(source["source_id"], f"sources[{index}].source_id")
        if source_id in by_id:
            raise ConventionSpecError(f"duplicate source_id {source_id!r}")
        by_id[source_id] = source
        _nonempty_string(source["title"], f"sources[{index}].title")
        _nonempty_string(source["role"], f"sources[{index}].role")
        equations = _sequence(source["equation_refs"], f"sources[{index}].equation_refs")
        if not equations or any(not isinstance(item, str) or not item for item in equations):
            raise ConventionSpecError(f"sources[{index}].equation_refs must be non-empty strings")
        digest = source["pdf_sha256"]
        if not isinstance(digest, str) or not _HEX_SHA256.fullmatch(digest):
            raise ConventionSpecError(f"sources[{index}].pdf_sha256 is not lowercase SHA-256")

    if set(by_id) != set(_PINNED_SOURCE_DATA):
        raise ConventionSpecError(
            "sources must pin exactly " + ", ".join(sorted(_PINNED_SOURCE_DATA))
        )
    for source_id, expected in _PINNED_SOURCE_DATA.items():
        source = by_id[source_id]
        for key in (
            "arxiv",
            "version",
            "source_url",
            "pdf_sha256",
            "renormalization_status",
            "target_convention",
        ):
            if source[key] != expected[key]:
                raise ConventionSpecError(
                    f"source {source_id!r} has wrong {key}: {source[key]!r}"
                )
        equations = set(source["equation_refs"])
        missing = expected["required_equations"] - equations
        if missing:
            raise ConventionSpecError(
                f"source {source_id!r} is missing equation pins {sorted(missing)}"
            )


def validate_convention_spec(data: Mapping[str, Any]) -> None:
    """Validate schema and the mathematical cross-convention invariants."""

    root = _mapping(data, "ConventionAndSourceSpec")
    _validate_exact_tree(root)
    _exact_keys(root, _TOP_LEVEL_KEYS, "ConventionAndSourceSpec")
    if root["schema_version"] != 1 or isinstance(root["schema_version"], bool):
        raise ConventionSpecError("schema_version must be integer 1")
    _nonempty_string(root["spec_id"], "spec_id")

    metric = _mapping(root["metric"], "metric")
    _exact_keys(metric, {"signature", "tensor", "scalar_product"}, "metric")
    _expect(metric, "signature", "mostly_minus", "metric")
    _expect(metric, "tensor", "eta=diag(+1,-1,-1,-1,...)", "metric")

    color = _mapping(root["color"], "color")
    _exact_keys(
        color,
        {
            "gauge_group",
            "generator_symbol",
            "generator_representation",
            "commutator",
            "trace_normalization",
            "structure_constant_definition",
            "adjoint_generator",
            "casimir_definition",
            "cubic_color_vertex",
            "normalization_audit",
        },
        "color",
    )
    _expect(color, "commutator", "[T^a,T^b]=i*sqrt(2)*f^{abc} T^c", "color")
    _expect(color, "trace_normalization", "Tr(T^a T^b)=delta^{ab}", "color")
    _expect(
        color,
        "structure_constant_definition",
        "f^{abc}=(-i/sqrt(2))*Tr([T^a,T^b] T^c)",
        "color",
    )
    _expect(color, "adjoint_generator", "(F_adj^a)_{bc}=-i*f^{abc}", "color")
    _expect(
        color,
        "casimir_definition",
        "f^{acd} f^{bcd}=C_A*delta^{ab}=N_c*delta^{ab}",
        "color",
    )
    _expect(
        color,
        "cubic_color_vertex",
        "tilde_f^{abc}=i*sqrt(2)*f^{abc}=Tr([T^a,T^b] T^c)",
        "color",
    )
    color_audit = _mapping(color["normalization_audit"], "color.normalization_audit")
    _exact_keys(
        color_audit,
        {
            "fundamental_trace_index",
            "commutator_f_factor_squared",
            "f_from_trace_factor_squared",
            "tilde_f_over_f_magnitude_squared",
            "graph_coupling_over_g_squared",
            "casimir_over_N_c",
        },
        "color.normalization_audit",
    )
    audit_values = {key: exact_fraction(value) for key, value in color_audit.items()}
    if audit_values["fundamental_trace_index"] != 1:
        raise ConventionSpecError("Tr(T^a T^b)=delta^{ab} requires trace index 1")
    if (
        audit_values["commutator_f_factor_squared"]
        * audit_values["f_from_trace_factor_squared"]
        != 1
    ):
        raise ConventionSpecError(
            "commutator and trace extraction sqrt(2) factors are inconsistent"
        )
    if (
        audit_values["tilde_f_over_f_magnitude_squared"]
        * audit_values["graph_coupling_over_g_squared"]
        != 1
    ):
        raise ConventionSpecError(
            "tilde_f and graph coupling sqrt(2) factors are inconsistent"
        )
    if audit_values["casimir_over_N_c"] != 1:
        raise ConventionSpecError("standard f normalization requires C_A/N_c=1")

    stripping = _mapping(root["stripping"], "stripping")
    _exact_keys(
        stripping,
        {
            "amplitude_object",
            "coupling",
            "cubic_vertex_matching",
            "sqrt2_policy",
            "global_i",
            "leading_color",
            "graph_symmetry",
            "graph_symmetry_definition",
        },
        "stripping",
    )
    _expect(
        stripping,
        "coupling",
        "with tilde_f graph vertices strip (g/sqrt(2))^(n-2+2L); at L=1 strip (g/sqrt(2))^n",
        "stripping",
    )
    _expect(
        stripping,
        "cubic_vertex_matching",
        "(g/sqrt(2))*tilde_f^{abc}=i*g*f^{abc}",
        "stripping",
    )
    _expect(
        stripping,
        "sqrt2_policy",
        "all sqrt(2) factors reside in tilde_f and g/sqrt(2); never absorb them into C_A or N_c",
        "stripping",
    )
    _expect(
        stripping,
        "global_i",
        "common_global_i_stripped_from_tree_and_one_loop_partial_amplitudes",
        "stripping",
    )

    dimreg = _mapping(root["dimensional_regularization"], "dimensional_regularization")
    _exact_keys(
        dimreg,
        {
            "regulator",
            "loop_measure",
            "propagator_denominator",
            "c_gamma",
            "s_epsilon",
            "renormalization_scale",
            "msbar_scale_policy",
            "schemes",
            "bridge",
        },
        "dimensional_regularization",
    )
    _expect(dimreg, "regulator", "D=4-2*epsilon", "dimensional_regularization")
    _expect(
        dimreg,
        "c_gamma",
        "cGamma=(4*pi)^epsilon*Gamma(1+epsilon)*Gamma(1-epsilon)^2/(16*pi^2*Gamma(1-2*epsilon))",
        "dimensional_regularization",
    )
    _expect(
        dimreg,
        "s_epsilon",
        "S_epsilon=(4*pi)^epsilon*exp(-gamma_E*epsilon)",
        "dimensional_regularization",
    )
    schemes = _mapping(dimreg["schemes"], "dimensional_regularization.schemes")
    _exact_keys(schemes, {"FDH", "HV"}, "dimensional_regularization.schemes")
    _expect(schemes, "FDH", "D_loop=4-2*epsilon; D_spin=4", "schemes")
    _expect(schemes, "HV", "D_loop=4-2*epsilon; D_spin=4-2*epsilon", "schemes")
    bridge = _mapping(dimreg["bridge"], "dimensional_regularization.bridge")
    _exact_keys(
        bridge,
        {
            "b0_definition",
            "pure_yang_mills_b0",
            "bare_to_msbar",
            "fdh_to_hv",
            "common_factor",
            "target_compatibility",
        },
        "dimensional_regularization.bridge",
    )
    _expect(bridge, "b0_definition", "b0=beta0/C_A", "bridge")
    _expect(
        bridge,
        "bare_to_msbar",
        "A_n^(1,MSbar,FDH)=A_n^(1,bare,FDH)-((n-2)/2)*(b0/epsilon)*cGamma*A_n^(0)",
        "bridge",
    )
    _expect(
        bridge,
        "fdh_to_hv",
        "A_n^(1,HV)=A_n^(1,FDH)-(1/3)*cGamma*A_n^(0)",
        "bridge",
    )
    _expect(
        bridge,
        "target_compatibility",
        "GZ bare_FDH and BDK MSbar_renormalized targets must be bridged before comparison and must never be mixed as one target",
        "bridge",
    )
    b0 = exact_fraction(bridge["pure_yang_mills_b0"])
    if b0 != Fraction(11, 3):
        raise ConventionSpecError("pure-Yang-Mills b0 must be the exact fraction 11/3")
    if bare_to_msbar_tree_shift(5, b0) != Fraction(-11, 2):
        raise ConventionSpecError("the parameterized n=5 UV bridge failed its -11/2 audit")
    if fdh_to_hv_tree_shift() != Fraction(-1, 3):
        raise ConventionSpecError("the FDH-to-HV bridge failed its -1/3 audit")

    parity = _mapping(root["parity"], "parity")
    _exact_keys(parity, {"levi_civita", "tr5_definition", "parity_sheets"}, "parity")
    _expect(parity, "levi_civita", "epsilon^{0123}=+1; epsilon_{0123}=-1", "parity")
    _expect(
        parity,
        "tr5_definition",
        "tr5(1234)=4*i*epsilon_{mu nu rho sigma} k1^mu k2^nu k3^rho k4^sigma",
        "parity",
    )

    spinors = _mapping(root["spinors"], "spinors")
    _exact_keys(
        spinors,
        {
            "momentum_bispinor",
            "angle_bracket",
            "square_bracket",
            "invariant_relation",
            "little_group_action",
            "amplitude_weight",
            "prefactor_policy",
            "mhv_12_tree_prefactor",
        },
        "spinors",
    )
    _expect(spinors, "invariant_relation", "<ij>[ji]=s_ij=2*k_i.k_j", "spinors")

    routing = _mapping(root["routing"], "routing")
    _exact_keys(
        routing,
        {
            "momentum_conservation",
            "orientation",
            "adjacent_definition",
            "inverse_shift_operator",
            "propagators",
            "route_shifts_to_ell_1",
            "cyclic_map",
        },
        "routing",
    )
    _expect(routing, "adjacent_definition", "ell_1=ell; ell_{i+1}=ell_i+k_i", "routing")
    shifts = _mapping(routing["route_shifts_to_ell_1"], "routing.route_shifts_to_ell_1")
    _exact_keys(shifts, {f"ell_{index}" for index in range(1, 6)}, "route shifts")
    expected_shifts = ("0", "k1", "k1+k2", "k1+k2+k3", "k1+k2+k3+k4=-k5")
    for index, expected in enumerate(expected_shifts, start=1):
        _expect(shifts, f"ell_{index}", expected, "route shifts")

    continuation = _mapping(root["analytic_continuation"], "analytic_continuation")
    _exact_keys(
        continuation,
        {
            "feynman_prescription",
            "invariant_prescription",
            "euclidean_origin",
            "logarithm_branch",
            "polylog_branch",
        },
        "analytic_continuation",
    )
    _expect(
        continuation,
        "invariant_prescription",
        "s_ij->s_ij+i0, hence log((-s_ij-i0)/mu_R^2)",
        "analytic_continuation",
    )

    field_spec = _mapping(root["coefficient_field"], "coefficient_field")
    _exact_keys(
        field_spec,
        {"base", "generator", "delta5", "relation", "field", "comparison_rule"},
        "coefficient_field",
    )
    _expect(field_spec, "generator", "tr5", "coefficient_field")
    _expect(
        field_spec,
        "delta5",
        "Delta5=det_{1<=i,j<=4}(2*k_i.k_j)",
        "coefficient_field",
    )
    _expect(field_spec, "relation", "tr5^2=Delta5", "coefficient_field")

    _validate_scalar_library(
        _mapping(root["scalar_integral_library"], "scalar_integral_library")
    )
    _validate_sources(root["sources"])


def exact_fraction(value: Fraction | int | str) -> Fraction:
    """Convert an integer or canonical rational string without accepting floats."""

    if isinstance(value, bool):
        raise TypeError("boolean is not an exact bridge coefficient")
    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str) and _RATIONAL.fullmatch(value):
        numerator, separator, denominator = value.partition("/")
        return Fraction(int(numerator), int(denominator) if separator else 1)
    raise TypeError("coefficient must be an int, Fraction, or canonical rational string")


def bare_to_msbar_tree_shift(n: int, b0: Fraction | int | str) -> Fraction:
    """Coefficient of ``cGamma*A_tree/epsilon`` in bare -> MSbar.

    The returned value is ``-(n-2)*b0/2``.  In particular, the pure-YM
    five-point value is derived from ``b0=11/3`` rather than embedded as an
    independent constant.
    """

    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError("n must be an integer")
    if n < 3:
        raise ValueError("an n-gluon amplitude requires n >= 3")
    return -Fraction(n - 2, 2) * exact_fraction(b0)


def msbar_to_bare_tree_shift(n: int, b0: Fraction | int | str) -> Fraction:
    """Inverse coefficient of ``cGamma*A_tree/epsilon``."""

    return -bare_to_msbar_tree_shift(n, b0)


def fdh_to_hv_tree_shift() -> Fraction:
    """Coefficient of ``cGamma*A_tree`` in the FDH -> HV bridge."""

    return Fraction(-1, 3)


def hv_to_fdh_tree_shift() -> Fraction:
    """Coefficient of ``cGamma*A_tree`` in the inverse scheme bridge."""

    return -fdh_to_hv_tree_shift()


@dataclass(frozen=True, slots=True)
class MasslessGluonPoleBridge:
    """Exact universal pole coefficients in the frozen amplitude convention.

    Coefficients multiply ``cGamma*A_tree``.  The adjacent logarithms are
    represented by their common coefficient and multiplicity, rather than by
    evaluating a branch-dependent logarithm in this convention-only layer.
    This object is an adapter target; it is not evidence that a loop amplitude
    has reproduced the poles.
    """

    multiplicity: int
    b0: Fraction
    double_pole: Fraction
    adjacent_log_count: int
    adjacent_log_single_pole: Fraction
    bare_constant_single_pole: Fraction
    bare_to_msbar_single_pole_shift: Fraction
    msbar_constant_single_pole: Fraction
    fdh_to_hv_finite_shift: Fraction

    def as_payload(self) -> dict[str, int | str]:
        def encode(value: Fraction) -> str:
            return (
                str(value.numerator)
                if value.denominator == 1
                else f"{value.numerator}/{value.denominator}"
            )

        return {
            "multiplicity": self.multiplicity,
            "b0": encode(self.b0),
            "double_pole": encode(self.double_pole),
            "adjacent_log_count": self.adjacent_log_count,
            "adjacent_log_single_pole": encode(
                self.adjacent_log_single_pole
            ),
            "bare_constant_single_pole": encode(
                self.bare_constant_single_pole
            ),
            "bare_to_msbar_single_pole_shift": encode(
                self.bare_to_msbar_single_pole_shift
            ),
            "msbar_constant_single_pole": encode(
                self.msbar_constant_single_pole
            ),
            "fdh_to_hv_finite_shift": encode(self.fdh_to_hv_finite_shift),
        }


def massless_gluon_pole_bridge(
    n: int, b0: Fraction | int | str
) -> MasslessGluonPoleBridge:
    """Derive the bare/MSbar pole bridge for an ``n``-gluon partial amplitude.

    In the convention frozen by ``conventions_5pt.yaml``, the bare FDH pole
    target normalized by ``cGamma*A_tree`` is

    ``-n/epsilon^2 + (sum_i log(-s_i/mu_R^2)-b0)/epsilon``.

    The MSbar constant single pole is derived by applying the general
    ``-(n-2)b0/2`` counterterm; it is never embedded as a separate five-point
    constant.
    """

    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError("n must be an integer")
    if n < 3:
        raise ValueError("an n-gluon amplitude requires n >= 3")
    exact_b0 = exact_fraction(b0)
    uv_shift = bare_to_msbar_tree_shift(n, exact_b0)
    bare_constant = -exact_b0
    return MasslessGluonPoleBridge(
        multiplicity=n,
        b0=exact_b0,
        double_pole=Fraction(-n),
        adjacent_log_count=n,
        adjacent_log_single_pole=Fraction(1),
        bare_constant_single_pole=bare_constant,
        bare_to_msbar_single_pole_shift=uv_shift,
        msbar_constant_single_pole=bare_constant + uv_shift,
        fdh_to_hv_finite_shift=fdh_to_hv_tree_shift(),
    )


# Concise aliases for clients that call these values "bridge coefficients".
bare_to_msbar_coefficient = bare_to_msbar_tree_shift
msbar_to_bare_coefficient = msbar_to_bare_tree_shift
fdh_to_hv_coefficient = fdh_to_hv_tree_shift
hv_to_fdh_coefficient = hv_to_fdh_tree_shift


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _thaw(child) for key, child in value.items()}
    if isinstance(value, (tuple, list)):
        return [_thaw(child) for child in value]
    return value


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze(child) for key, child in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(child) for child in value)
    return value


def _canonical_json(data: Mapping[str, Any]) -> str:
    return json.dumps(
        _thaw(data),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


@dataclass(frozen=True, slots=True)
class ConventionAndSourceSpec:
    """Deeply immutable, content-addressed convention specification."""

    _canonical: str = field(repr=False)
    _content_sha256: str
    _data: Mapping[str, Any] = field(repr=False, compare=False, hash=False)

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any]) -> "ConventionAndSourceSpec":
        owned = _thaw(_mapping(data, "ConventionAndSourceSpec"))
        validate_convention_spec(owned)
        canonical = _canonical_json(owned)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return cls(canonical, digest, _freeze(owned))

    @classmethod
    def from_file(cls, path: str | Path) -> "ConventionAndSourceSpec":
        return load_convention_spec(path)

    @property
    def content_sha256(self) -> str:
        return self._content_sha256

    @property
    def stable_hash(self) -> str:
        """Alias emphasizing that formatting and YAML key order do not matter."""

        return self._content_sha256

    @property
    def canonical_json(self) -> str:
        return self._canonical

    @property
    def data(self) -> Mapping[str, Any]:
        return self._data

    @property
    def scalar_integral_library(self) -> Mapping[str, Any]:
        return self._data["scalar_integral_library"]

    @property
    def sources(self) -> tuple[Mapping[str, Any], ...]:
        return self._data["sources"]

    @property
    def pure_yang_mills_b0(self) -> Fraction:
        bridge = self._data["dimensional_regularization"]["bridge"]
        return exact_fraction(bridge["pure_yang_mills_b0"])

    def source(self, source_id: str) -> Mapping[str, Any]:
        for source in self.sources:
            if source["source_id"] == source_id:
                return source
        raise KeyError(source_id)

    def section(self, name: str) -> Any:
        return self._data[name]

    def to_dict(self) -> dict[str, Any]:
        return _thaw(self._data)

    def __getitem__(self, key: str) -> Any:
        return self._data[key]


def load_convention_spec(path: str | Path) -> ConventionAndSourceSpec:
    """Load YAML/JSON, validate it, then detach it from all mutable input data."""

    spec_path = Path(path)
    text = spec_path.read_text(encoding="utf-8")
    if spec_path.suffix.lower() in {".yaml", ".yml"}:
        if yaml is None:
            raise RuntimeError("PyYAML is required for convention YAML files")
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    return ConventionAndSourceSpec.from_mapping(_mapping(data, "ConventionAndSourceSpec"))


def convention_spec_hash(value: ConventionAndSourceSpec | Mapping[str, Any]) -> str:
    """Return the semantic SHA-256 hash of a spec or candidate mapping."""

    if isinstance(value, ConventionAndSourceSpec):
        return value.content_sha256
    return ConventionAndSourceSpec.from_mapping(value).content_sha256


__all__ = [
    "ConventionAndSourceSpec",
    "ConventionSpecError",
    "SCALAR_LIBRARY_BLOCKED",
    "bare_to_msbar_coefficient",
    "bare_to_msbar_tree_shift",
    "convention_spec_hash",
    "exact_fraction",
    "fdh_to_hv_coefficient",
    "fdh_to_hv_tree_shift",
    "hv_to_fdh_coefficient",
    "hv_to_fdh_tree_shift",
    "load_convention_spec",
    "msbar_to_bare_coefficient",
    "msbar_to_bare_tree_shift",
    "validate_convention_spec",
]
