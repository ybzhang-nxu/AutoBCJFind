"""Draft exact rational-function theorem for the H1/H2 current formula.

The stage is deliberately independent of the historical ten-point checks.  It
uses a five-variable rational chart of the massless five-point spinor variety,
proves that the chart is dominant, and prepares a denominator-cleared FLINT
pipeline for an exact characteristic-zero comparison of the current formula
with the isolated BDK all-plus and single-minus targets.

The checked-in draft does *not* write a formal CAS and does not yet claim the
theorem.  Its public no-store pilot covers the chart, the complete registered
denominator alphabet, and the hardest primitive needed by the streaming
backend.  The target modules are imported only by :func:`compare_after_freeze`
and therefore cannot affect candidate construction.
"""
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
import hashlib
import importlib
import json
import os
from pathlib import Path
import resource
import sys
from time import perf_counter
from typing import Any, Iterable, Mapping, Sequence

import yaml

from flint import fmpq_mpoly, fmpq_mpoly_ctx

from .artifact_dag import canonical_json_bytes, canonical_json_hash


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT
    / "specs/phase3_h1_h2_current_formula_rational_function_theorem_5pt.yaml"
)
STAGE_ID = "5pt-phase3-h1-h2-current-formula-rational-function-theorem-v1"
DRAFT_STATUS = "PHASE3_H1_H2_RATIONAL_FUNCTION_THEOREM_DRAFT_PRETARGET_ONLY"
READY_STATUS = "PHASE3_H1_H2_CURRENT_FORMULA_RATIONAL_FUNCTION_IDENTITY_VERIFIED"

PROFILE_IDS = (
    "H1_positive",
    "H1_parity_swap",
    "H2_positive",
    "H2_parity_swap",
)
TARGET_MODULES = (
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)
TARGET_ADAPTER_MODULE = "autobcj_minireplay.phase3_h1_h2_bdk_chart_target"

# The exact audit of the frozen symbolic table found 277 distinct canonical
# coefficients.  These bounds are intentionally repeated in the StageSpec and
# validated fail-closed before a full candidate build may start.
KIRA_EXACT_BOUNDS = {
    "unique_canonical_coefficient_count": 277,
    "numerator_total_degree_max": 17,
    "denominator_total_degree_max": 15,
    "numerator_multidegree_max_d_s12_s23_s34_s45_s51": [3, 14, 14, 14, 14, 14],
    "denominator_multidegree_max_d_s12_s23_s34_s45_s51": [3, 12, 12, 12, 12, 12],
    "numerator_term_count_max": 2122,
    "denominator_term_count_max": 284,
}

KIRA_INVARIANT_FACTOR_CAPS = {
    "f01": 1,
    "f02": 1,
    "f03": 1,
    "f04": 1,
    "f05": 1,
    "f06": 4,
    "f07": 4,
    "f08": 4,
    "f09": 4,
    "f10": 4,
    "f11": 1,
    "f12": 4,
    "f13": 4,
    "f14": 4,
    "f15": 4,
    "f16": 1,
    "f17": 4,
    "f18": 1,
    "f19": 1,
}

STREAMING_EXACT_UPPER_BOUNDS = {
    "source_contributions": 14632,
    "source_union": 472,
    "Kira_product_terms": 9021,
    "master_factor_buckets": 4836,
}

STREAMING_SUBSET_EVIDENCE = {
    "pentagon": {
        "graph_id": "G5L5-f920484cc482ee4fda1af2d0634c1c92581e495da59969958fd25d401e84c5c6",
        "profile_id": "H1_positive",
        "prime": 2129999953,
        "coordinates_x_y_z_a_b": [2, 5, 7, 11, 13],
        "numerator_term_count": 269018,
        "source_term_count": 252,
        "source_values_sha256": "ac79b6aeef683be6133f738e88cdbc0cc7ce895a6ef13d58e0e6ff69deb96af4",
        "canonical_11MI_components_sha256": "f35a06783d62d28ffd768c6c716658b50f58a86b73aadfda87b6d836259fa275",
        "source_and_11MI_residual_nonzero_count": 0,
        "measured_process_maxrss_kib": 292768,
        "measured_total_wall_seconds": 116.78,
    },
    "tree_symmetry": {
        "graph_id": "G5L2-0c3506eaa681d859d8560e8f446ba2b4f3763129ebf51eb3817ab2da68c0e571",
        "profile_id": "H1_positive",
        "prime": 2129999953,
        "coordinates_x_y_z_a_b": [2, 5, 7, 11, 13],
        "tree_count": 3,
        "descendant_count": 8,
        "symmetry_factor": "1/2",
        "numerator_term_count": 132126,
        "source_term_count": 101,
        "source_values_sha256": "51aa5c62beeab1808e18d76db59a1f6154957e11120e0055451e68569db505be",
        "source_residual_nonzero_count": 0,
        "measured_process_maxrss_kib": 277160,
        "measured_total_wall_seconds": 94.5,
    },
}

FUNCTIONAL_LAURENT_CONTRACT = {
    "implemented_target_unread": True,
    "epsilon_series_power_range": [-1, 2],
    "input_degree_caps": {
        "numerator_total_degree": 128,
        "denominator_total_degree": 128,
        "numerator_multidegree_d_x_y_z_a_b": [3, 40, 40, 40, 40, 40],
        "denominator_multidegree_d_x_y_z_a_b": [3, 40, 40, 40, 40, 40],
    },
    "factor_cap_derivation": (
        "source_LCM_x4_plus_Kira_leading_factor_caps_x4_plus_scalar_box_s_t"
    ),
    "factor_cap_audits": {
        "H1_positive": {
            "sha256": "145e383ec4adcd0718cf29d877aac36032c7259a80707a5b653b0e1665cc422a",
            "maximum_cap": 86,
            "cap_sum": 401,
        },
        "H1_parity_swap": {
            "sha256": "ae381329a92669e85dc6d2e375194dcd88dcd1f2f555834537331ea9ae7785a9",
            "maximum_cap": 94,
            "cap_sum": 413,
        },
        "H2_positive": {
            "sha256": "b54800c491c295dbb9d3c63c86046fc7bff3b8dc5bff8f40d07bcc4e917d2ca6",
            "maximum_cap": 86,
            "cap_sum": 405,
        },
        "H2_parity_swap": {
            "sha256": "55f6a13ff88e1c5afbe84c28f3f4e68c75e515065a25490654d4aa83ef79556f",
            "maximum_cap": 94,
            "cap_sum": 409,
        },
    },
    "required_functional_identities": {
        "epsilon^-2": 0,
        "epsilon^-1": 0,
        "five_formal_logs": 0,
        "P5_epsilon_valuation_at_least": 1,
    },
    "numeric_functional_guard": {
        "performed": True,
        "prime": 2129999953,
        "coordinates_x_y_z_a_b": [2, 5, 7, 11, 13],
        "profile_ids": ["H1_positive", "H2_positive"],
        "regular_graph_count_each": 31,
        "source_inventory_count_each": 472,
        "candidate_freeze_sha256": "37a30abf8a10873abeab9c5837e0e9512fc118eb70aaf44a67281c2eb086532c",
        "H1_source_sha256": "0e00723d22facd86b90e8a8c98eb4258017435795dcb8eea640a2c3589d62dbc",
        "H1_11MI_sha256": "22ab42a607b945523ded312eee484dd6398c8e744a4cc3d2df22944bb6f09ca2",
        "H1_finite_mod_prime": 1230665233,
        "H2_source_sha256": "6fa9fc8e37e9f63ffb96268adb1f02476814bd8e3b0212ad31296e23959fae9c",
        "H2_11MI_sha256": "11f9f5492f7c8f060c2b33ce3eacdcecc56f5c4b0dda80e904554c81e7ef5683",
        "H2_finite_mod_prime": 186992744,
        "all_poles_logs_and_target_residuals_zero": True,
        "measured_wall_seconds": 175.11,
        "measured_process_maxrss_kib": 157912,
        "filesystem_outputs_blocks": 0,
        "formal_CAS_written": False,
    },
    "post_freeze_verify_interface": {
        "same_fresh_process_retains_live_CandidateFreeze": True,
        "default_full_no_store_target_unread": True,
        "requires_explicit_full_stream_authorization": True,
        "requires_separate_post_freeze_target_authorization": True,
        "formal_and_filesystem_writes": False,
    },
    "full_four_profile_run_performed": False,
}

PRETARGET_IMPLEMENTATION_SHA256 = {
    "artifact_dag": "0cf55fe78fbc18c5c414d54c1049c29a4cd8c6d4235d7d8da4e87a79a27138d3",
    "current_formula": "7a3fd2c66ba268979f92604deba813673e6fbe327b7ee3bca3e63b9e15326715",
    "integrand_polynomial": "e15f7493ae8f2687c4025c80de4638d4953bdc196211d23d0cd6226cb5115bb2",
    "amplitude_profile_integrand_family": "9780540ab0476bd2974ddb3bafef89b72b16f4552b55877dd262c9cc28023e70",
    "integrand_reduction_bridge": "48b17cf8810e006f79cb6c6fb7547174ea4b460c452c5295081d5531f27e15b6",
    "graph_color_assembly": "ebad7569e3693055e5086e68239709bb379f3705065ebaafc83240b586fefb69",
    "graph_color_registry": "575f85132633fd7c75c3a40424cee027d85728576598c353034bc37824ae7c25",
    "symbolic_dynamic_kira_reduction": "d58eb246618a69c36dc91dec95910dfa2db1bd94f694005d408d4ab20efd7015",
    "dynamic_kira_reduction": "b624c8d880d68edff56094653dafd69aaa7380b7d7b0c9b2a223765dac30b54f",
    "canonical_integral_basis": "cbe32134c5198c721933620e291545467302b3e023b5d347994a96d674b42466",
    "all_plus_nlo_smoke": "83ca1eb1cb25b850a23634a376ed5d04684df9ca39548ba2317b459cf88563cc",
}

PRETARGET_ARTIFACT_ENVELOPES = {
    "current_formula_manifest": {
        "artifact_type": "artifact_bundle_manifest",
        "spec_hash": "1c8623c358094b2981d929a9b129644e06c9699a3c1390959c859cbb6d80469a",
        "content_hash": "8f871bc55c43f990d1cda6641749fc9c3fe0f441a5a0375d9e348fdf69464b88",
    },
    "current_formula_solution": {
        "artifact_type": "current_formula_unique_solution",
        "spec_hash": "1c8623c358094b2981d929a9b129644e06c9699a3c1390959c859cbb6d80469a",
        "content_hash": "4ff8b4f08fb3368160d059e6103f93dbad3be3df0bb7ee7831a2e8fe6ecc659e",
    },
    "graph_color_assembly": {
        "artifact_type": "five_point_formula_shaped_graph_color_assembly_certificate",
        "spec_hash": "48e53856b2c6049df98a0ee58d175bb94346c716c16dcb7238ce4cc6469d2bb4",
        "content_hash": "63c460900b7fa417c3c07c3c4eb748b5b29ebe818225cd91f34a94bda428b5a1",
    },
    "symbolic_Kira_manifest": {
        "artifact_type": "artifact_bundle_manifest",
        "spec_hash": "7a94d58a4c02c5dae67950933461301b5aeb480a1c8b5a4d6f6f72da8ed4b8d6",
        "content_hash": "7cbd306025e28b93d34fc883450f00e552170095533024a797cedff9130457bf",
    },
    "symbolic_Kira_table": {
        "artifact_type": "SymbolicDynamicKiraReductionTable",
        "spec_hash": "7a94d58a4c02c5dae67950933461301b5aeb480a1c8b5a4d6f6f72da8ed4b8d6",
        "content_hash": "5b7ce38dd7cafceb6f1d96605ccca0b7509019dcb87239f65fb56d5e3b628951",
    },
    "symbolic_Kira_certificate": {
        "artifact_type": "SymbolicDynamicKiraReductionCertificate",
        "spec_hash": "7a94d58a4c02c5dae67950933461301b5aeb480a1c8b5a4d6f6f72da8ed4b8d6",
        "content_hash": "b0e1da15e52cf19e58ca0c2415ad2b10745b0cc6947bb8b8b7ac1e02637a4c1c",
    },
}


class Phase3H1H2TheoremError(ValueError):
    """Raised when a draft theorem contract or exact identity is invalid."""


class FullCandidateExtractionPending(Phase3H1H2TheoremError):
    """Raised before any target read when the full 31-graph stream is absent."""


def _plain(value: Any) -> Any:
    return json.loads(canonical_json_bytes(value).decode("utf-8"))


def _poly_text(value: fmpq_mpoly) -> str:
    return str(value).replace("^", "**")


def _det2(left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly]) -> fmpq_mpoly:
    return left[0] * right[1] - left[1] * right[0]


def _determinant(
    matrix: Sequence[Sequence[fmpq_mpoly]],
    zero: fmpq_mpoly,
    one: fmpq_mpoly,
) -> fmpq_mpoly:
    size = len(matrix)
    if size == 0:
        return one
    if any(len(row) != size for row in matrix):
        raise Phase3H1H2TheoremError("determinant requires a square matrix")
    if size == 1:
        return matrix[0][0]
    result = zero
    for column, entry in enumerate(matrix[0]):
        minor = [
            list(row[:column]) + list(row[column + 1 :]) for row in matrix[1:]
        ]
        result += (-1 if column % 2 else 1) * entry * _determinant(
            minor, zero, one
        )
    return result


@dataclass(frozen=True)
class MPolyFraction:
    """Canonical fraction of multivariate polynomials over ``Q``."""

    numerator: fmpq_mpoly
    denominator: fmpq_mpoly

    @classmethod
    def make(
        cls, numerator: fmpq_mpoly | int, denominator: fmpq_mpoly | int = 1
    ) -> "MPolyFraction":
        polynomial = numerator if isinstance(numerator, fmpq_mpoly) else None
        if polynomial is None and isinstance(denominator, fmpq_mpoly):
            polynomial = denominator
        if polynomial is None:
            raise Phase3H1H2TheoremError(
                "at least one fraction operand must fix an fmpq_mpoly context"
            )
        context = polynomial.context()
        num = numerator if isinstance(numerator, fmpq_mpoly) else context.constant(numerator)
        den = denominator if isinstance(denominator, fmpq_mpoly) else context.constant(denominator)
        if not den:
            raise ZeroDivisionError("zero polynomial denominator")
        if not num:
            return cls(context.constant(0), context.constant(1))
        common = num.gcd(den)
        num = num / common
        den = den / common
        scale = den.leading_coefficient()
        num = num / scale
        den = den / scale
        return cls(num, den)

    @classmethod
    def from_poly(cls, value: fmpq_mpoly) -> "MPolyFraction":
        return cls.make(value, 1)

    def _coerce(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        if isinstance(other, MPolyFraction):
            return other
        return MPolyFraction.make(other, self.denominator.context().constant(1))

    def __add__(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        rhs = self._coerce(other)
        return MPolyFraction.make(
            self.numerator * rhs.denominator + rhs.numerator * self.denominator,
            self.denominator * rhs.denominator,
        )

    def __radd__(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        return self + other

    def __neg__(self) -> "MPolyFraction":
        return MPolyFraction.make(-self.numerator, self.denominator)

    def __sub__(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        return self + (-self._coerce(other))

    def __rsub__(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        return self._coerce(other) - self

    def __mul__(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        rhs = self._coerce(other)
        return MPolyFraction.make(
            self.numerator * rhs.numerator, self.denominator * rhs.denominator
        )

    def __rmul__(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        return self * other

    def __truediv__(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        rhs = self._coerce(other)
        if not rhs.numerator:
            raise ZeroDivisionError("division by a zero rational function")
        return MPolyFraction.make(
            self.numerator * rhs.denominator, self.denominator * rhs.numerator
        )

    def __rtruediv__(self, other: "MPolyFraction | fmpq_mpoly | int") -> "MPolyFraction":
        return self._coerce(other) / self

    def __pow__(self, exponent: int) -> "MPolyFraction":
        if type(exponent) is not int or exponent < 0:
            raise Phase3H1H2TheoremError("fraction exponent must be nonnegative")
        return MPolyFraction.make(
            self.numerator**exponent, self.denominator**exponent
        )

    @property
    def is_zero(self) -> bool:
        return not bool(self.numerator)

    def payload(self) -> dict[str, Any]:
        return {
            "numerator": _poly_text(self.numerator),
            "denominator": _poly_text(self.denominator),
            "numerator_term_count": len(self.numerator),
            "denominator_term_count": len(self.denominator),
            "numerator_total_degree": int(self.numerator.total_degree()),
            "denominator_total_degree": int(self.denominator.total_degree()),
            "numerator_multidegree": [int(value) for value in self.numerator.degrees()],
            "denominator_multidegree": [int(value) for value in self.denominator.degrees()],
        }


@dataclass(frozen=True)
class SpinorChart:
    context: fmpq_mpoly_ctx
    variables: tuple[fmpq_mpoly, ...]
    lambdas: tuple[tuple[fmpq_mpoly, fmpq_mpoly], ...]
    tilde_lambdas: tuple[tuple[fmpq_mpoly, fmpq_mpoly], ...]
    parity_swap: bool

    @property
    def zero(self) -> fmpq_mpoly:
        return self.context.constant(0)

    @property
    def one(self) -> fmpq_mpoly:
        return self.context.constant(1)

    def angle(self, left: int, right: int) -> fmpq_mpoly:
        return _det2(self.lambdas[left], self.lambdas[right])

    def square(self, left: int, right: int) -> fmpq_mpoly:
        # Same convention as helicity_kinematics.square_bracket.
        return -_det2(self.tilde_lambdas[left], self.tilde_lambdas[right])

    def sij(self, left: int, right: int) -> fmpq_mpoly:
        return self.angle(left, right) * self.square(right, left)

    def adjacent_invariants(self) -> tuple[fmpq_mpoly, ...]:
        return tuple(self.sij(index, (index + 1) % 5) for index in range(5))

    def tr5(self) -> fmpq_mpoly:
        return (
            self.angle(0, 1)
            * self.square(1, 2)
            * self.angle(2, 3)
            * self.square(3, 0)
            - self.square(0, 1)
            * self.angle(1, 2)
            * self.square(2, 3)
            * self.angle(3, 0)
        )


def build_spinor_chart(*, parity_swap: bool = False) -> SpinorChart:
    """Return the dominant five-variable massless five-point chart.

    Momentum conservation holds identically because the first two right-handed
    spinors are solved from the remaining three.
    """

    context = fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b"))
    x, y, z, a, b = context.gens()
    zero, one = context.constant(0), context.constant(1)
    lambdas = (
        (one, zero),
        (zero, one),
        (one, one),
        (one, x),
        (one, y),
    )
    tilde = (
        (-one - a, -z - b),
        (-one - y * a, -x * z - y * b),
        (one, zero),
        (zero, z),
        (a, b),
    )
    if parity_swap:
        lambdas, tilde = tilde, lambdas
    return SpinorChart(
        context=context,
        variables=(x, y, z, a, b),
        lambdas=lambdas,
        tilde_lambdas=tilde,
        parity_swap=parity_swap,
    )


def _factor_texts(polynomial: fmpq_mpoly) -> dict[str, int]:
    _constant, factors = polynomial.factor()
    result: dict[str, int] = {}
    for factor, power in factors:
        monic = factor / factor.leading_coefficient()
        result[_poly_text(monic)] = max(result.get(_poly_text(monic), 0), int(power))
    return result


def _tau(chart: SpinorChart) -> fmpq_mpoly:
    x, y, z, a, b = chart.variables
    return x * y * z * a + x * y * a * b - x * z * a + x * b - y * a * b - y * b


def _kira_kinematic_factors(chart: SpinorChart) -> dict[str, fmpq_mpoly]:
    s12, s23, s34, s45, s51 = chart.adjacent_invariants()
    return {
        "f05": s12,
        "f06": s12 + s23 - s45,
        "f07": s12 - s34,
        "f08": s12 - s34 + s51,
        "f09": s12 - s34 - s45,
        "f10": s12 - s45,
        "f11": s23,
        "f12": s23 + s34 - s51,
        "f13": s23 - s45,
        "f14": s23 - s45 - s51,
        "f15": s23 - s51,
        "f16": s34,
        "f17": s34 - s51,
        "f18": s45,
        "f19": s51,
    }


def _registered_chart_factors() -> dict[str, fmpq_mpoly]:
    chart = build_spinor_chart()
    factors: dict[str, fmpq_mpoly] = {}
    for polynomial in _kira_kinematic_factors(chart).values():
        _constant, raw_factors = polynomial.factor()
        for factor, _power in raw_factors:
            monic = factor / factor.leading_coefficient()
            factors[_poly_text(monic)] = monic
    factors[_poly_text(_tau(chart))] = _tau(chart)
    if len(factors) != 21:
        raise Phase3H1H2TheoremError(
            f"expected the exact 21-factor chart alphabet, found {len(factors)}"
        )
    return dict(sorted(factors.items()))


def registered_chart_alphabet() -> tuple[str, ...]:
    return tuple(_registered_chart_factors())


def pretarget_import_audit() -> dict[str, Any]:
    """Prove that neither pretarget module has a static target import edge."""

    source_paths = (
        Path(__file__).resolve(),
        ROOT
        / "src/autobcj_minireplay/phase3_h1_h2_current_formula_streaming.py",
        ROOT
        / "src/autobcj_minireplay/phase3_h1_h2_functional_laurent.py",
    )
    imported = []
    module_records = []
    for source_path in source_paths:
        tree = ast.parse(
            source_path.read_text(encoding="utf-8"), filename=str(source_path)
        )
        module_imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                module_imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                module_imports.append(("." * node.level) + module)
        imported.extend(module_imports)
        module_records.append(
            {
                "module_path": str(source_path.relative_to(ROOT)),
                "static_imports": sorted(module_imports),
            }
        )
    forbidden = [
        name
        for name in imported
        if any(
            name.lstrip(".") == candidate
            or name.lstrip(".").endswith(candidate.rsplit(".", 1)[-1])
            for candidate in (*TARGET_MODULES, TARGET_ADAPTER_MODULE)
        )
    ]
    if forbidden:
        raise Phase3H1H2TheoremError(
            f"pretarget AST imports a target module: {forbidden}"
        )
    return {
        "module_path": module_records[0]["module_path"],
        "module_paths": [record["module_path"] for record in module_records],
        "module_records": module_records,
        "static_imports": sorted(imported),
        "forbidden_static_imports": [],
        "target_adapter_only_reachable_by_post_freeze_dynamic_import": True,
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _require_sha256(value: Any, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or value != value.lower()
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise Phase3H1H2TheoremError(f"{label} must be a lowercase SHA-256")
    return value


def pretarget_source_pin_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Verify every candidate-side artifact/source without reading target code."""

    pins = spec.get("source_pins")
    if not isinstance(pins, Mapping):
        raise Phase3H1H2TheoremError("source_pins must be a mapping")
    artifacts = pins.get("candidate_artifacts")
    implementations = pins.get("candidate_implementations")
    if not isinstance(artifacts, Mapping) or not isinstance(implementations, Mapping):
        raise Phase3H1H2TheoremError("candidate source pins are incomplete")

    artifact_records = []
    for label, expected in PRETARGET_ARTIFACT_ENVELOPES.items():
        record = artifacts.get(label)
        if not isinstance(record, Mapping) or {
            key: record.get(key) for key in ("artifact_type", "spec_hash", "content_hash")
        } != expected:
            raise Phase3H1H2TheoremError(f"candidate artifact envelope changed: {label}")
        path = ROOT / str(record.get("path"))
        try:
            envelope = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise Phase3H1H2TheoremError(f"cannot read pinned artifact {label}: {exc}") from exc
        observed = {
            key: envelope.get(key) for key in ("artifact_type", "spec_hash", "content_hash")
        }
        if observed != expected:
            raise Phase3H1H2TheoremError(f"live candidate artifact changed: {label}")
        artifact_records.append({"label": label, "path": str(path.relative_to(ROOT)), **observed})

    implementation_records = []
    for label, expected_hash in PRETARGET_IMPLEMENTATION_SHA256.items():
        record = implementations.get(label)
        if not isinstance(record, Mapping) or record.get("sha256") != expected_hash:
            raise Phase3H1H2TheoremError(f"candidate implementation pin changed: {label}")
        path = ROOT / str(record.get("path"))
        observed_hash = _sha256_file(path)
        if observed_hash != expected_hash:
            raise Phase3H1H2TheoremError(f"live candidate implementation changed: {label}")
        implementation_records.append(
            {"label": label, "path": str(path.relative_to(ROOT)), "sha256": observed_hash}
        )

    stage_sources = pins.get("draft_stage_sources")
    if not isinstance(stage_sources, Mapping):
        raise Phase3H1H2TheoremError("draft stage source pins are absent")
    for label in (
        "module",
        "streaming_engine",
        "functional_laurent",
        "CLI",
        "tests",
    ):
        record = stage_sources.get(label)
        if not isinstance(record, Mapping):
            raise Phase3H1H2TheoremError(f"draft source pin is absent: {label}")
        expected = _require_sha256(record.get("sha256"), f"draft_stage_sources.{label}.sha256")
        path = ROOT / str(record.get("path"))
        if _sha256_file(path) != expected:
            raise Phase3H1H2TheoremError(f"live draft stage source changed: {label}")

    # Hashes for target-side files are syntax-checked but deliberately not
    # opened here.  The post-freeze adapter performs their live verification.
    postfreeze = pins.get("post_freeze_target_sources")
    if not isinstance(postfreeze, Mapping):
        raise Phase3H1H2TheoremError("post-freeze target pins are absent")
    for label in ("adapter", "all_plus_target", "single_minus_target"):
        record = postfreeze.get(label)
        if not isinstance(record, Mapping):
            raise Phase3H1H2TheoremError(f"post-freeze target pin is absent: {label}")
        _require_sha256(record.get("sha256"), f"post_freeze_target_sources.{label}.sha256")
    pdf = postfreeze.get("BDK_pdf")
    if not isinstance(pdf, Mapping) or pdf != {
        "source_id": "hep-ph/9302280v1",
        "url": "https://arxiv.org/pdf/hep-ph/9302280v1",
        "sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
        "local_cache_read_during_pretarget": False,
    }:
        raise Phase3H1H2TheoremError("BDK PDF provenance pin changed")

    return {
        "candidate_artifact_count": len(artifact_records),
        "candidate_artifacts": artifact_records,
        "candidate_implementation_count": len(implementation_records),
        "candidate_implementations": implementation_records,
        "draft_stage_sources_verified": True,
        "post_freeze_target_hashes_syntax_checked_only": True,
        "post_freeze_target_source_file_read_count": 0,
    }


def chart_audit() -> dict[str, Any]:
    positive = build_spinor_chart()
    parity = build_spinor_chart(parity_swap=True)
    x, y, z, a, b = positive.variables

    # Four momentum-conservation bispinor entries vanish coefficientwise.
    momentum_sum = []
    for row in range(2):
        for column in range(2):
            momentum_sum.append(
                sum(
                    (
                        positive.lambdas[index][row]
                        * positive.tilde_lambdas[index][column]
                        for index in range(5)
                    ),
                    positive.zero,
                )
            )
    if any(momentum_sum):
        raise Phase3H1H2TheoremError("chart momentum conservation is not an identity")
    mass_shell = [
        _det2(positive.lambdas[index], positive.lambdas[index])
        * _det2(positive.tilde_lambdas[index], positive.tilde_lambdas[index])
        for index in range(5)
    ]
    if any(mass_shell):
        raise Phase3H1H2TheoremError("chart masslessness is not an identity")

    invariants = positive.adjacent_invariants()
    parity_invariants = parity.adjacent_invariants()
    if invariants != parity_invariants:
        raise Phase3H1H2TheoremError("parity changed an adjacent invariant")
    jacobian = _determinant(
        [[value.derivative(index) for index in range(5)] for value in invariants],
        positive.zero,
        positive.one,
    )
    tau = _tau(positive)
    expected_jacobian = z**2 * tau
    if jacobian != expected_jacobian:
        raise Phase3H1H2TheoremError("five-invariant Jacobian identity changed")
    positive_tr5 = positive.tr5()
    parity_tr5 = parity.tr5()
    if positive_tr5 != z * tau or parity_tr5 != -positive_tr5:
        raise Phase3H1H2TheoremError("parity/tr5 chart identity changed")

    alphabet = registered_chart_alphabet()
    return {
        "schema_version": 1,
        "variable_order": ["x", "y", "z", "a", "b"],
        "momentum_conservation_component_count": 4,
        "all_momentum_conservation_components_zero": True,
        "mass_shell_identity_count": 5,
        "all_mass_shell_identities_zero": True,
        "adjacent_invariants": [_poly_text(value) for value in invariants],
        "parity_preserves_adjacent_invariants": True,
        "tr5_positive": _poly_text(positive_tr5),
        "tr5_parity_swap": _poly_text(parity_tr5),
        "parity_flips_tr5": True,
        "jacobian_determinant": _poly_text(jacobian),
        "jacobian_equals_z_times_tr5": True,
        "zariski_dense_on_complement_of_z_times_tau": True,
        "denominator_alphabet": list(alphabet),
        "denominator_alphabet_count": len(alphabet),
        "denominator_alphabet_sha256": canonical_json_hash(list(alphabet)),
    }


def fresh_holdout_audit(spec: Mapping[str, Any]) -> dict[str, Any]:
    """Check every pre-registered holdout node against all 21 bad factors."""

    validate_stage_spec(spec)
    factors = _registered_chart_factors()
    records = []
    for node in spec["fresh_finite_field_holdout"]["nodes"]:
        prime = node["prime"]
        coordinates = tuple(node["coordinates_x_y_z_a_b"])
        values = {
            name: int(polynomial(*coordinates)) % prime
            for name, polynomial in factors.items()
        }
        zeros = [name for name, value in values.items() if value == 0]
        if zeros:
            raise Phase3H1H2TheoremError(
                f"pre-registered holdout hits bad factors at {node['node_id']}: {zeros}"
            )
        records.append(
            {
                **node,
                "factor_count": len(values),
                "all_registered_factors_nonzero": True,
                "ordered_factor_values_sha256": canonical_json_hash(
                    [{"factor": name, "value": values[name]} for name in sorted(values)]
                ),
            }
        )
    return {
        "node_count": len(records),
        "sheet_evaluation_count": sum(len(record["sheets"]) for record in records),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "no_retry_no_replacement": True,
    }


def _outer(left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly]) -> list[fmpq_mpoly]:
    return [left[0] * right[0], left[0] * right[1], left[1] * right[0], left[1] * right[1]]


def _lower(vector: Sequence[fmpq_mpoly]) -> list[fmpq_mpoly]:
    return [vector[3], -vector[2], -vector[1], vector[0]]


def _dot(
    left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly], zero: fmpq_mpoly
) -> fmpq_mpoly:
    lowered = _lower(right)
    return sum((left[index] * lowered[index] for index in range(4)), zero)


def _vector_add(
    left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly]
) -> list[fmpq_mpoly]:
    return [left[index] + right[index] for index in range(4)]


def _matrix_outer(
    left: Sequence[fmpq_mpoly], right: Sequence[fmpq_mpoly]
) -> list[list[fmpq_mpoly]]:
    return [[left[row] * right[column] for column in range(4)] for row in range(4)]


def _matrix_multiply(
    left: Sequence[Sequence[fmpq_mpoly]],
    right: Sequence[Sequence[fmpq_mpoly]],
    zero: fmpq_mpoly,
) -> list[list[fmpq_mpoly]]:
    return [
        [
            sum((left[row][inner] * right[inner][column] for inner in range(4)), zero)
            for column in range(4)
        ]
        for row in range(4)
    ]


def _unscaled_polarization(
    chart: SpinorChart, leg: int, helicity: int
) -> list[fmpq_mpoly]:
    reference = (leg + 1) % 5
    if helicity == 1:
        return _outer(chart.lambdas[reference], chart.tilde_lambdas[leg])
    if helicity == -1:
        return _outer(chart.lambdas[leg], chart.tilde_lambdas[reference])
    raise Phase3H1H2TheoremError("helicity must be +/-1")


def _build_unscaled_c12345(
    *, helicities: Sequence[int], parity_swap: bool
) -> tuple[fmpq_mpoly, int]:
    """Build ``prod polarization denominators * C(12345)`` in loop components."""

    if len(helicities) != 5:
        raise Phase3H1H2TheoremError("the C primitive needs five helicities")
    context = fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b", "L0", "L1", "L2", "L3"))
    x, y, z, a, b, *loop = context.gens()
    zero, one = context.constant(0), context.constant(1)
    lambdas = ((one, zero), (zero, one), (one, one), (one, x), (one, y))
    tilde = (
        (-one - a, -z - b),
        (-one - y * a, -x * z - y * b),
        (one, zero),
        (zero, z),
        (a, b),
    )
    if parity_swap:
        lambdas, tilde = tilde, lambdas
    chart = SpinorChart(
        context=context,
        variables=(x, y, z, a, b),
        lambdas=lambdas,
        tilde_lambdas=tilde,
        parity_swap=parity_swap,
    )
    momenta = [_outer(lambdas[index], tilde[index]) for index in range(5)]
    polarizations = [
        _unscaled_polarization(chart, index, helicity)
        for index, helicity in enumerate(helicities)
    ]
    matrix = [[one if row == column else zero for column in range(4)] for row in range(4)]
    running = list(loop)
    empty = one
    for momentum, polarization in zip(momenta, polarizations):
        scalar = _dot(running, polarization, zero)
        left = _matrix_outer(momentum, _lower(polarization))
        right = _matrix_outer(polarization, _lower(momentum))
        field_strength = [
            [left[row][column] - right[row][column] for column in range(4)]
            for row in range(4)
        ]
        g_matrix = [
            [
                field_strength[row][column]
                - (scalar if row == column else zero)
                for column in range(4)
            ]
            for row in range(4)
        ]
        matrix = _matrix_multiply(matrix, g_matrix, zero)
        empty = -empty * scalar
        running = _vector_add(running, momentum)
    # FDH u=D_spin-2=2 gives (u-4)=-2 in the four-dimensional matrix trace.
    result = sum((matrix[index][index] for index in range(4)), zero) - 2 * empty
    loop_rank = int(
        max((sum(monomial[5:]) for monomial in result.monoms()), default=0)
    )
    return result, loop_rank


def _loop_to_y_cleared(
    polynomial: fmpq_mpoly, *, loop_rank: int
) -> fmpq_mpoly:
    """Substitute the exact ``L -> Y`` adjugate map after multiplying by det^rank."""

    output = fmpq_mpoly_ctx.get(("x", "y", "z", "a", "b", "Y1", "Y2", "Y3", "Y4", "Y5"))
    x, y, z, a, b, *Y = output.gens()
    zero, one = output.constant(0), output.constant(1)
    lambdas = ((one, zero), (zero, one), (one, one), (one, x), (one, y))
    tilde = (
        (-one - a, -z - b),
        (-one - y * a, -x * z - y * b),
        (one, zero),
        (zero, z),
        (a, b),
    )
    momenta = [_outer(lambdas[index], tilde[index]) for index in range(5)]
    system = [_lower(momenta[index]) for index in range(4)]
    determinant = _determinant(system, zero, one)
    adjugate = [
        [
            (-1 if (row + column) % 2 else 1)
            * _determinant(
                [
                    [
                        system[source_row][source_column]
                        for source_column in range(4)
                        if source_column != row
                    ]
                    for source_row in range(4)
                    if source_row != column
                ],
                zero,
                one,
            )
            for column in range(4)
        ]
        for row in range(4)
    ]
    prefix = [zero, zero, zero, zero]
    rhs = []
    for index in range(4):
        before = _dot(prefix, prefix, zero)
        prefix = _vector_add(prefix, momenta[index])
        after = _dot(prefix, prefix, zero)
        rhs.append((Y[index + 1] - Y[index] - (after - before)) / 2)
    numerators = [
        sum((adjugate[row][column] * rhs[column] for column in range(4)), zero)
        for row in range(4)
    ]

    extended = fmpq_mpoly_ctx.get(
        ("x", "y", "z", "a", "b", "L0", "L1", "L2", "L3", "H")
    )
    terms = {}
    for monomial, coefficient in polynomial.terms():
        degree = sum(monomial[5:])
        if degree > loop_rank:
            raise Phase3H1H2TheoremError("loop homogenization rank is too small")
        terms[tuple(monomial) + (loop_rank - degree,)] = coefficient
    homogenized = extended.from_dict(terms)
    return homogenized.compose(x, y, z, a, b, *numerators, determinant)


def _mem_available_gib() -> float:
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / (1024 * 1024)
    raise Phase3H1H2TheoremError("/proc/meminfo lacks MemAvailable")


def require_full_pilot_memory_gate(*, estimated_peak_gib: float) -> dict[str, Any]:
    available = _mem_available_gib()
    required = 70.0 if estimated_peak_gib > 8.0 else estimated_peak_gib + 8.0
    if available < required:
        raise FullCandidateExtractionPending(
            f"full pilot memory gate: available={available:.2f}GiB required={required:.2f}GiB"
        )
    return {
        "MemAvailable_GiB": round(available, 3),
        "estimated_peak_GiB": estimated_peak_gib,
        "required_MemAvailable_GiB": required,
        "passed": True,
    }


def run_backend_pilot() -> dict[str, Any]:
    """Run the no-write denominator-cleared B1 primitive pilot for four profiles."""

    records = []
    started = perf_counter()
    for profile_id in PROFILE_IDS:
        helicities = [1, 1, 1, 1, 1] if profile_id.startswith("H1") else [-1, 1, 1, 1, 1]
        parity_swap = profile_id.endswith("parity_swap")
        primitive_started = perf_counter()
        primitive, loop_rank = _build_unscaled_c12345(
            helicities=helicities, parity_swap=parity_swap
        )
        build_seconds = perf_counter() - primitive_started
        transform_started = perf_counter()
        transformed = _loop_to_y_cleared(primitive, loop_rank=loop_rank)
        transform_seconds = perf_counter() - transform_started
        if loop_rank != 5 or not transformed:
            raise Phase3H1H2TheoremError("FLINT pilot lost the rank-five B1 primitive")
        records.append(
            {
                "profile_id": profile_id,
                "loop_rank": loop_rank,
                "loop_component_term_count": len(primitive),
                "loop_component_total_degree": int(primitive.total_degree()),
                "loop_component_multidegree": [int(value) for value in primitive.degrees()],
                "denominator_cleared_Y_term_count": len(transformed),
                "denominator_cleared_Y_total_degree": int(transformed.total_degree()),
                "denominator_cleared_Y_multidegree": [int(value) for value in transformed.degrees()],
                "build_seconds": round(build_seconds, 6),
                "transform_seconds": round(transform_seconds, 6),
                "transformed_polynomial_sha256": canonical_json_hash(
                    {
                        "profile_id": profile_id,
                        "polynomial": _poly_text(transformed),
                    }
                ),
            }
        )
    return {
        "schema_version": 1,
        "pilot_scope": "B1_C12345_denominator_cleared_characteristic_zero_FLINT_only",
        "profile_count": len(records),
        "records": records,
        "records_sha256": canonical_json_hash(records),
        "wall_seconds": round(perf_counter() - started, 6),
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "formal_CAS_written": False,
        "full_31_graph_candidate_extracted": False,
        "external_target_module_imported": False,
    }


@dataclass(frozen=True)
class CandidateFreeze:
    """Content commitment that must exist before any BDK target import."""

    candidate_maps: Mapping[str, MPolyFraction]
    evidence: Mapping[str, Any]
    content_hash: str


def freeze_candidate_maps(
    candidate_maps: Mapping[str, MPolyFraction], evidence: Mapping[str, Any]
) -> CandidateFreeze:
    if tuple(candidate_maps) != PROFILE_IDS:
        raise Phase3H1H2TheoremError("candidate freeze requires all four ordered profiles")
    required = {
        "full_31_graph_stream_complete": True,
        "all_472_sources_reduced": True,
        "symbolic_poles_and_logs_zero": True,
        "P5_coefficient_valuation_at_least_one_functionally": True,
        "target_modules_imported": False,
        "formal_CAS_written": False,
    }
    if dict(evidence) != required:
        raise Phase3H1H2TheoremError("candidate evidence is incomplete or overclaims")
    payload = {
        "stage_id": STAGE_ID,
        "profiles": [
            {"profile_id": profile, "candidate": candidate_maps[profile].payload()}
            for profile in PROFILE_IDS
        ],
        "evidence": required,
    }
    return CandidateFreeze(dict(candidate_maps), required, canonical_json_hash(payload))


def compare_after_freeze(freeze: CandidateFreeze) -> dict[str, Any]:
    """Lazily open target provenance and compare exact coefficient maps."""

    if not isinstance(freeze, CandidateFreeze) or len(freeze.content_hash) != 64:
        raise Phase3H1H2TheoremError("a valid pretarget candidate freeze is required")
    imported_before = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if imported_before:
        raise Phase3H1H2TheoremError(
            f"target module was imported before candidate freeze: {imported_before}"
        )
    adapter = importlib.import_module(TARGET_ADAPTER_MODULE)
    provenance = adapter.verify_target_provenance(freeze.content_hash)

    comparisons = []
    for profile_id in PROFILE_IDS:
        target = adapter.target_fraction(profile_id)
        residual = freeze.candidate_maps[profile_id] - target
        if not residual.is_zero:
            raise Phase3H1H2TheoremError(
                f"first exact H1/H2 rational-function mismatch: {profile_id}"
            )
        comparisons.append(
            {
                "profile_id": profile_id,
                "candidate_sha256": canonical_json_hash(
                    freeze.candidate_maps[profile_id].payload()
                ),
                "target_sha256": canonical_json_hash(target.payload()),
                "cleared_residual_term_count": 0,
                "exact_zero": True,
            }
        )
    return {
        "schema_version": 1,
        "status": READY_STATUS,
        "candidate_freeze_sha256": freeze.content_hash,
        "target_provenance": provenance,
        "target_modules_imported_only_after_candidate_freeze": True,
        "comparisons": comparisons,
        "comparisons_sha256": canonical_json_hash(comparisons),
        "current_formula_H1_H2_function_identity": True,
        "generic_reconstructed_representative_claimed": False,
        "scientific_full_numerator_certificate": False,
    }


def validate_stage_spec(spec: Mapping[str, Any]) -> None:
    if spec.get("schema_version") != 1 or spec.get("stage_id") != STAGE_ID:
        raise Phase3H1H2TheoremError("unsupported H1/H2 theorem StageSpec")
    if spec.get("status") != DRAFT_STATUS:
        raise Phase3H1H2TheoremError("draft StageSpec status changed")
    chart = spec.get("rational_chart")
    if not isinstance(chart, Mapping) or chart.get("variable_order") != ["x", "y", "z", "a", "b"]:
        raise Phase3H1H2TheoremError("five-variable chart order changed")
    if chart.get("jacobian_determinant") != "z**2*tau" or chart.get("tr5") != "z*tau":
        raise Phase3H1H2TheoremError("chart Jacobian/tr5 registration changed")

    bounds = spec.get("symbolic_Kira_exact_bounds")
    if bounds != KIRA_EXACT_BOUNDS:
        raise Phase3H1H2TheoremError("symbolic Kira exact degree/term bounds changed")
    invariant_caps = spec.get("symbolic_Kira_denominator_factor_caps")
    if invariant_caps != KIRA_INVARIANT_FACTOR_CAPS:
        raise Phase3H1H2TheoremError("Kira denominator cap registry changed")
    for factor_id in ("f06", "f07", "f08", "f09", "f10", "f12", "f13", "f14", "f15", "f17"):
        if invariant_caps.get(factor_id) != 4:
            raise Phase3H1H2TheoremError("a spurious Kira factor cap dropped below four")

    denominator = spec.get("chart_denominator_contract")
    if not isinstance(denominator, Mapping):
        raise Phase3H1H2TheoremError("chart denominator contract is absent")
    alphabet = denominator.get("irreducible_alphabet")
    if not isinstance(alphabet, list) or tuple(sorted(alphabet)) != registered_chart_alphabet():
        raise Phase3H1H2TheoremError("chart denominator alphabet is not the exact 21-factor set")
    tau_text = _poly_text(_tau(build_spinor_chart()))
    if tau_text not in alphabet:
        raise Phase3H1H2TheoremError("Gram/Jacobian tau factor is missing")
    pullback = denominator.get("Kira_pullback_caps")
    if not isinstance(pullback, Mapping) or pullback.get("z") != 8:
        raise Phase3H1H2TheoremError("Kira chart pullback z cap dropped below eight")
    tree = denominator.get("regular_graph_tree_LCM_caps")
    expected_tree = {
        "a": 2,
        "x*z*a+x*z-y*z*a+y*b-z-b": 2,
        "z*a-b": 2,
        "x*z+y*b": 2,
        "x-1": 2,
        "x-y": 2,
        "y": 2,
        "z": 2,
    }
    if tree != expected_tree:
        raise Phase3H1H2TheoremError("regular-graph tree denominator factors changed")

    extraction = spec.get("candidate_extraction")
    if not isinstance(extraction, Mapping) or extraction.get("ordered_profiles") != list(PROFILE_IDS):
        raise Phase3H1H2TheoremError("candidate profile matrix changed")
    if extraction.get("backend") != "python_flint_fmpq_mpoly_denominator_cleared_streaming":
        raise Phase3H1H2TheoremError("candidate exact backend changed")
    if extraction.get("full_pilot_MemAvailable_gate_GiB") != 70:
        raise Phase3H1H2TheoremError("full pilot memory gate changed")
    if extraction.get("full_pilot_estimated_peak_GiB") != 32 or extraction.get(
        "full_pilot_peak_is_measured"
    ) is not False:
        raise Phase3H1H2TheoremError("unmeasured full-pilot estimate changed")
    streaming_contract = {
        "streaming_source_layer_implemented": True,
        "characteristic_zero_472x11_Kira_row_layer_implemented": True,
        "full_31_graph_factor_bucket_aggregation_implemented_not_run": True,
        "bucket_key": (
            "canonical_source_denominator_plus_sorted_Kira_factor_id_power_signature"
        ),
        "Kira_global_LCM_expanded_only_once_during_explicit_final_clear": True,
        "Kira_global_LCM_expanded_term_count": 937545,
        "chunk_contract": "one_graph_at_a_time_interruptible_checkpoint_free_no_write",
        "exact_upper_bounds": STREAMING_EXACT_UPPER_BOUNDS,
        "measured_source_subsets": STREAMING_SUBSET_EVIDENCE,
    }
    if any(extraction.get(key) != value for key, value in streaming_contract.items()):
        raise Phase3H1H2TheoremError("streaming/Kira subset contract changed")
    if extraction.get("functional_Laurent_contract") != FUNCTIONAL_LAURENT_CONTRACT:
        raise Phase3H1H2TheoremError("functional Laurent contract changed")

    holdout = spec.get("fresh_finite_field_holdout")
    expected_nodes = [
        {
            "node_id": "phase3-h1-h2-holdout-p0-n0",
            "prime": 2129999953,
            "coordinates_x_y_z_a_b": [2, 5, 7, 11, 13],
            "sheets": ["positive", "parity_swap"],
        },
        {
            "node_id": "phase3-h1-h2-holdout-p0-n1",
            "prime": 2129999953,
            "coordinates_x_y_z_a_b": [3, 8, 17, 19, 23],
            "sheets": ["positive", "parity_swap"],
        },
        {
            "node_id": "phase3-h1-h2-holdout-p1-n0",
            "prime": 2129999873,
            "coordinates_x_y_z_a_b": [5, 9, 13, 17, 29],
            "sheets": ["positive", "parity_swap"],
        },
        {
            "node_id": "phase3-h1-h2-holdout-p1-n1",
            "prime": 2129999873,
            "coordinates_x_y_z_a_b": [7, 12, 19, 23, 31],
            "sheets": ["positive", "parity_swap"],
        },
    ]
    if not isinstance(holdout, Mapping) or holdout.get("nodes") != expected_nodes:
        raise Phase3H1H2TheoremError("fresh holdout nodes changed")
    if holdout.get("bad_factor_policy") != "abort_entire_holdout_stage_no_retry_no_replacement":
        raise Phase3H1H2TheoremError("fresh holdout no-retry policy changed")

    boundary = spec.get("target_read_boundary")
    if not isinstance(boundary, Mapping) or boundary != {
        "candidate_maps_content_addressed_before_target_import": True,
        "target_modules_imported_during_pretarget": False,
        "target_values_or_source_used_to_choose_degree_alphabet_or_support": False,
        "comparison_rule": "clear_registered_denominators_then_exact_Q_coefficient_map_zero",
    }:
        raise Phase3H1H2TheoremError("target-lazy read boundary changed")
    claim = spec.get("claim_boundary")
    if not isinstance(claim, Mapping) or any(
        claim.get(key) is not False
        for key in (
            "formal_artifact_write_authorized",
            "full_candidate_extraction_complete",
            "H1_function_identity_verified",
            "H2_function_identity_verified",
            "generic_reconstructed_representative_verified",
            "scientific_full_numerator_certificate",
        )
    ):
        raise Phase3H1H2TheoremError("draft claim boundary overclaims")


def load_stage_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    try:
        parsed = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Phase3H1H2TheoremError(f"cannot load H1/H2 theorem StageSpec: {exc}") from exc
    if not isinstance(parsed, Mapping):
        raise Phase3H1H2TheoremError("H1/H2 theorem StageSpec root must be a mapping")
    result = _plain(dict(parsed))
    validate_stage_spec(result)
    return result


def stage_spec_hash(spec: Mapping[str, Any]) -> str:
    validate_stage_spec(spec)
    return canonical_json_hash(dict(spec))


def build_no_store_pilot(
    spec_path: str | Path = DEFAULT_SPEC_PATH,
) -> dict[str, Any]:
    loaded_before = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if loaded_before:
        raise Phase3H1H2TheoremError(
            f"pretarget pilot requires a fresh process; targets already loaded: {loaded_before}"
        )
    spec = load_stage_spec(spec_path)
    imports = pretarget_import_audit()
    sources = pretarget_source_pin_audit(spec)
    chart = chart_audit()
    holdouts = fresh_holdout_audit(spec)
    backend = run_backend_pilot()
    loaded_after = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if loaded_after:
        raise Phase3H1H2TheoremError(
            f"pretarget pilot opened a target module: {loaded_after}"
        )
    return {
        "schema_version": 1,
        "stage_id": STAGE_ID,
        "status": DRAFT_STATUS,
        "stage_spec_sha256": stage_spec_hash(spec),
        "pretarget_import_audit": imports,
        "pretarget_source_pin_audit": sources,
        "chart_audit": chart,
        "fresh_holdout_audit": holdouts,
        "backend_pilot": backend,
        "readiness": {
            "chart_and_denominator_contract_complete": True,
            "B1_FLINT_streaming_pilot_complete": True,
            "functional_Laurent_layer_implemented": True,
            "two_profile_numeric_functional_guard_complete": True,
            "full_31_graph_30_nonzero_column_stream_complete": False,
            "candidate_maps_frozen": False,
            "target_modules_imported": False,
            "formal_CAS_written": False,
        },
        "claim_boundary": spec["claim_boundary"],
    }


@dataclass(frozen=True)
class FullCandidateNoStoreResult:
    freeze: CandidateFreeze
    profile_summaries: tuple[Mapping[str, Any], ...]
    memory_gate: Mapping[str, Any]

    def diagnostic_payload(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "candidate_freeze_sha256": self.freeze.content_hash,
            "profile_summaries": list(self.profile_summaries),
            "memory_gate": dict(self.memory_gate),
            "target_modules_imported": False,
            "formal_CAS_written": False,
            "post_freeze_target_comparison_performed": False,
        }


@dataclass(frozen=True)
class FullVerifyNoStoreResult:
    candidate: FullCandidateNoStoreResult
    comparison: Mapping[str, Any]

    def diagnostic_payload(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "stage_id": STAGE_ID,
            "candidate_freeze_sha256": self.candidate.freeze.content_hash,
            "profile_summaries": list(self.candidate.profile_summaries),
            "memory_gate": dict(self.candidate.memory_gate),
            "post_freeze_comparison": dict(self.comparison),
            "target_modules_imported_only_after_candidate_freeze": True,
            "formal_CAS_written": False,
            "filesystem_writes_performed": False,
        }


def full_candidate_no_store(
    *,
    estimated_peak_gib: float = 32.0,
    authorize_full_stream: bool = False,
) -> FullCandidateNoStoreResult:
    """Build and freeze all four target-unread functional maps without writes."""

    if authorize_full_stream is not True:
        raise FullCandidateExtractionPending(
            "full candidate requires explicit --authorize-full-stream"
        )
    memory_gate = require_full_pilot_memory_gate(estimated_peak_gib=estimated_peak_gib)
    loaded = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if loaded:
        raise Phase3H1H2TheoremError(
            f"target module loaded before full candidate stream: {loaded}"
        )
    streaming = importlib.import_module(
        "autobcj_minireplay.phase3_h1_h2_current_formula_streaming"
    )
    functional = importlib.import_module(
        "autobcj_minireplay.phase3_h1_h2_functional_laurent"
    )
    candidate_maps: dict[str, MPolyFraction] = {}
    summaries = []
    for profile_id in PROFILE_IDS:
        master_map = streaming.aggregate_characteristic_zero_masters_no_store(
            profile_id
        )
        candidate = functional.build_functional_laurent_candidate(master_map)
        if not candidate.eligible_for_candidate_freeze:
            raise Phase3H1H2TheoremError(
                f"functional candidate is incomplete: {profile_id}"
            )
        candidate_maps[profile_id] = candidate.candidate_fraction
        payload = candidate.candidate_fraction.payload()
        summaries.append(
            {
                "profile_id": profile_id,
                "candidate_sha256": canonical_json_hash(payload),
                "numerator_term_count": payload["numerator_term_count"],
                "denominator_term_count": payload["denominator_term_count"],
                "all_poles_and_logs_zero": True,
                "P5_valuation_at_least_one": True,
                "full_31_graph_stream_complete": True,
                "source_union_count": master_map.source_union_count,
                "process_maxrss_kib": resource.getrusage(
                    resource.RUSAGE_SELF
                ).ru_maxrss,
            }
        )
        del candidate, master_map
    freeze = freeze_candidate_maps(
        candidate_maps,
        {
            "full_31_graph_stream_complete": True,
            "all_472_sources_reduced": True,
            "symbolic_poles_and_logs_zero": True,
            "P5_coefficient_valuation_at_least_one_functionally": True,
            "target_modules_imported": False,
            "formal_CAS_written": False,
        },
    )
    loaded_after = [
        name for name in (*TARGET_MODULES, TARGET_ADAPTER_MODULE) if name in sys.modules
    ]
    if loaded_after:
        raise Phase3H1H2TheoremError(
            f"target module loaded during full candidate stream: {loaded_after}"
        )
    return FullCandidateNoStoreResult(
        freeze=freeze,
        profile_summaries=tuple(summaries),
        memory_gate=memory_gate,
    )


def full_verify_no_store(
    *,
    estimated_peak_gib: float = 32.0,
    authorize_full_stream: bool = False,
    authorize_post_freeze_target: bool = False,
) -> FullVerifyNoStoreResult:
    """Build four maps and compare BDK targets after their live freeze."""

    if authorize_post_freeze_target is not True:
        raise FullCandidateExtractionPending(
            "full verification requires explicit --authorize-post-freeze-target"
        )
    candidate = full_candidate_no_store(
        estimated_peak_gib=estimated_peak_gib,
        authorize_full_stream=authorize_full_stream,
    )
    if not isinstance(candidate.freeze, CandidateFreeze):
        raise Phase3H1H2TheoremError(
            "post-freeze comparison did not receive a live CandidateFreeze"
        )
    comparison = compare_after_freeze(candidate.freeze)
    if comparison.get("candidate_freeze_sha256") != candidate.freeze.content_hash:
        raise Phase3H1H2TheoremError("post-freeze comparison hash changed")
    comparisons = comparison.get("comparisons")
    if (
        not isinstance(comparisons, list)
        or len(comparisons) != 4
        or any(record.get("exact_zero") is not True for record in comparisons)
    ):
        raise Phase3H1H2TheoremError("post-freeze comparison is incomplete")
    return FullVerifyNoStoreResult(candidate=candidate, comparison=comparison)


def master_laurent_stream_no_store(
    *,
    profile_id: str,
    estimated_peak_gib: float = 32.0,
    authorize_full_stream: bool = False,
) -> dict[str, Any]:
    """Run one full 31-graph characteristic-zero Kira stream without writes."""

    if profile_id not in PROFILE_IDS:
        raise Phase3H1H2TheoremError(f"unknown profile: {profile_id}")
    if authorize_full_stream is not True:
        raise FullCandidateExtractionPending(
            "master stream requires explicit --authorize-full-stream"
        )
    memory_gate = require_full_pilot_memory_gate(
        estimated_peak_gib=estimated_peak_gib
    )
    streaming = importlib.import_module(
        "autobcj_minireplay.phase3_h1_h2_current_formula_streaming"
    )
    result = streaming.aggregate_characteristic_zero_masters_no_store(profile_id)
    payload = result.diagnostic_payload()
    payload["memory_gate"] = memory_gate
    return payload


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "status",
            "pilot",
            "subset-source",
            "subset-kira",
            "numeric-functional-guard",
            "master-stream-no-store",
            "full-no-store",
            "full-verify-no-store",
            "build-formal",
        ),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--estimated-peak-gib", type=float, default=32.0)
    parser.add_argument("--profile", choices=PROFILE_IDS, default="H1_positive")
    parser.add_argument("--authorize-full-stream", action="store_true")
    parser.add_argument("--authorize-post-freeze-target", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.command == "status":
        spec = load_stage_spec(arguments.spec)
        print(
            json.dumps(
                {
                    "stage_id": STAGE_ID,
                    "status": DRAFT_STATUS,
                    "stage_spec_sha256": stage_spec_hash(spec),
                    "formal_artifact_write_authorized": False,
                    "full_candidate_extraction_complete": False,
                },
                sort_keys=True,
            )
        )
        return 0
    if arguments.command == "pilot":
        print(json.dumps(build_no_store_pilot(arguments.spec), sort_keys=True))
        return 0
    if arguments.command in ("subset-source", "subset-kira"):
        streaming = importlib.import_module(
            "autobcj_minireplay.phase3_h1_h2_current_formula_streaming"
        )
        function = (
            streaming.run_one_graph_source_crosscheck
            if arguments.command == "subset-source"
            else streaming.run_one_graph_kira_crosscheck
        )
        print(json.dumps(function(profile_id=arguments.profile), sort_keys=True))
        return 0
    if arguments.command == "numeric-functional-guard":
        functional = importlib.import_module(
            "autobcj_minireplay.phase3_h1_h2_functional_laurent"
        )
        print(
            json.dumps(
                functional.run_numeric_functional_point_guard(), sort_keys=True
            )
        )
        return 0
    if arguments.command == "master-stream-no-store":
        print(
            json.dumps(
                master_laurent_stream_no_store(
                    profile_id=arguments.profile,
                    estimated_peak_gib=arguments.estimated_peak_gib,
                    authorize_full_stream=arguments.authorize_full_stream,
                ),
                sort_keys=True,
            )
        )
        return 0
    if arguments.command == "full-no-store":
        result = full_candidate_no_store(
            estimated_peak_gib=arguments.estimated_peak_gib,
            authorize_full_stream=arguments.authorize_full_stream,
        )
        print(json.dumps(result.diagnostic_payload(), sort_keys=True))
        return 0
    if arguments.command == "full-verify-no-store":
        result = full_verify_no_store(
            estimated_peak_gib=arguments.estimated_peak_gib,
            authorize_full_stream=arguments.authorize_full_stream,
            authorize_post_freeze_target=arguments.authorize_post_freeze_target,
        )
        print(json.dumps(result.diagnostic_payload(), sort_keys=True))
        return 0
    raise FullCandidateExtractionPending(
        "formal artifact writes are not authorized for the draft H1/H2 theorem"
    )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "CandidateFreeze",
    "DEFAULT_SPEC_PATH",
    "DRAFT_STATUS",
    "FullCandidateExtractionPending",
    "FullCandidateNoStoreResult",
    "FullVerifyNoStoreResult",
    "FUNCTIONAL_LAURENT_CONTRACT",
    "KIRA_EXACT_BOUNDS",
    "KIRA_INVARIANT_FACTOR_CAPS",
    "MPolyFraction",
    "PROFILE_IDS",
    "Phase3H1H2TheoremError",
    "READY_STATUS",
    "STAGE_ID",
    "STREAMING_EXACT_UPPER_BOUNDS",
    "STREAMING_SUBSET_EVIDENCE",
    "build_no_store_pilot",
    "build_spinor_chart",
    "chart_audit",
    "compare_after_freeze",
    "freeze_candidate_maps",
    "fresh_holdout_audit",
    "full_candidate_no_store",
    "full_verify_no_store",
    "load_stage_spec",
    "master_laurent_stream_no_store",
    "registered_chart_alphabet",
    "pretarget_import_audit",
    "require_full_pilot_memory_gate",
    "run_backend_pilot",
    "stage_spec_hash",
    "validate_stage_spec",
]
