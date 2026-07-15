"""Unprivileged cache prototype for H1/H2 functional rational clearing.

This module is deliberately outside the active theorem and formal-successor
source sets.  It does not run the 31-graph stream, import a target, or write a
formal artifact.  It prototypes three per-profile caches used by repeated
``FactoredChartRationalSum.cleared`` calls:

* canonical denominator factorizations;
* observed-factor-signature LCMs; and
* ``(LCM signature, denominator)`` multipliers.

The batch interface clears pole, logarithm, and finite sums together while
retaining the exact baseline numerator, denominator, factor-power record, and
canonical fraction bytes.  Promotion remains unauthorized until a later full
profile replay independently proves equivalence.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter
import resource
import sys
from typing import Any, Mapping, Sequence

import yaml

from .artifact_dag import canonical_json_bytes, canonical_json_hash
from . import phase3_h1_h2_functional_laurent as baseline
from .phase3_h1_h2_current_formula_rational_function_theorem import (
    PROFILE_IDS,
    _poly_text,
    registered_chart_alphabet,
)
from .phase3_h1_h2_current_formula_streaming import (
    build_source_denominator_registry,
)


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_PATH = (
    ROOT / "specs/phase3_h1_h2_functional_clear_cache_prototype_5pt.yaml"
)
STAGE_ID = "5pt-phase3-h1-h2-functional-clear-cache-prototype-v1"
STATUS = "UNAUTHORIZED_EXACT_EQUIVALENCE_PROTOTYPE_ONLY"
REAL_PROBE_PROFILE = "H1_positive"
FORBIDDEN_TARGET_MODULES = (
    "autobcj_minireplay.phase3_h1_h2_bdk_chart_target",
    "autobcj_minireplay.all_plus_benchmark",
    "autobcj_minireplay.single_minus_bdk_target",
)


class FunctionalClearCachePrototypeError(RuntimeError):
    """A cache invariant, exact-equivalence check, or prototype gate changed."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """Safe recursive YAML loader rejecting duplicate mapping keys."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader,
    node: yaml.MappingNode,
    deep: bool = False,
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    output: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in output:
            raise FunctionalClearCachePrototypeError(
                f"duplicate prototype StageSpec key rejected: {key!r}"
            )
        output[key] = loader.construct_object(value_node, deep=deep)
    return output


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise FunctionalClearCachePrototypeError(
            f"{label} must be a string-keyed mapping"
        )
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise FunctionalClearCachePrototypeError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Any, expected: Sequence[str], label: str) -> Mapping[str, Any]:
    result = _mapping(value, label)
    if set(result) != set(expected):
        raise FunctionalClearCachePrototypeError(f"{label} keys changed")
    return result


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and value == value.lower()
        and all(character in "0123456789abcdef" for character in value)
    )


def validate_spec(spec: Mapping[str, Any]) -> None:
    _exact_keys(
        spec,
        (
            "schema_version",
            "stage_id",
            "status",
            "scope",
            "source_pins",
            "frozen_successor_boundary",
            "cache_contract",
            "validation_contract",
            "authorization",
            "claim_boundary",
        ),
        "prototype StageSpec",
    )
    if (
        spec.get("schema_version") != 1
        or spec.get("stage_id") != STAGE_ID
        or spec.get("status") != STATUS
        or spec.get("scope")
        != "per_profile_functional_denominator_clear_cache_exact_equivalence"
    ):
        raise FunctionalClearCachePrototypeError("prototype StageSpec identity changed")
    pins = _mapping(spec["source_pins"], "prototype source pins")
    if not pins:
        raise FunctionalClearCachePrototypeError("prototype source pins are empty")
    for name, raw_record in pins.items():
        record = _exact_keys(raw_record, ("path", "sha256"), f"source pin {name}")
        path_text = record["path"]
        if (
            not isinstance(path_text, str)
            or not path_text
            or path_text.startswith("/")
            or ".." in Path(path_text).parts
            or not _is_sha256(record["sha256"])
        ):
            raise FunctionalClearCachePrototypeError(f"unsafe source pin {name}")
    if spec["frozen_successor_boundary"] != {
        "stage_id": "5pt-phase3-h1-h2-rational-function-formal-successor-v1",
        "stage_spec_scientific_sha256": (
            "ef7622e2e4fcc9d87c761b19014cd95a7b520265e1e3a14b48994361f6a245e1"
        ),
        "registration_state_excluded_from_scientific_root": True,
        "prototype_not_imported_by_successor": True,
    }:
        raise FunctionalClearCachePrototypeError(
            "frozen formal-successor scientific boundary changed"
        )
    cache_contract = _exact_keys(
        spec["cache_contract"],
        (
            "scope",
            "denominator_factorization_cache",
            "observed_signature_LCM_cache",
            "signature_denominator_multiplier_cache",
            "batch_labels",
            "cache_lifetime",
        ),
        "cache contract",
    )
    if cache_contract != {
        "scope": "one_profile_one_fresh_process",
        "denominator_factorization_cache": True,
        "observed_signature_LCM_cache": True,
        "signature_denominator_multiplier_cache": True,
        "batch_labels": "poles_logs_finite",
        "cache_lifetime": "discard_after_profile",
    }:
        raise FunctionalClearCachePrototypeError("cache contract changed")
    validation = _exact_keys(
        spec["validation_contract"],
        (
            "synthetic_exact_equivalence",
            "real_lightweight_profile",
            "real_31_graph_run",
            "canonical_numerator_denominator_bytes_root_equal",
            "tamper_and_denominator_negative_controls",
            "resource_diagnostics_not_promotion_evidence",
        ),
        "validation contract",
    )
    if validation != {
        "synthetic_exact_equivalence": True,
        "real_lightweight_profile": REAL_PROBE_PROFILE,
        "real_31_graph_run": False,
        "canonical_numerator_denominator_bytes_root_equal": True,
        "tamper_and_denominator_negative_controls": True,
        "resource_diagnostics_not_promotion_evidence": True,
    }:
        raise FunctionalClearCachePrototypeError("validation contract changed")
    if spec["authorization"] != {
        "full_profile_execution_authorized": False,
        "formal_artifact_write_authorized": False,
        "replace_active_successor_authorized": False,
    }:
        raise FunctionalClearCachePrototypeError("prototype authorization changed")
    if spec["claim_boundary"] != {
        "algorithmically_promoted": False,
        "full_profile_equivalence_verified": False,
        "H1_H2_theorem_changed": False,
        "target_module_imported": False,
        "formal_CAS_written": False,
    }:
        raise FunctionalClearCachePrototypeError("prototype claim boundary changed")


def load_spec(path: str | Path = DEFAULT_SPEC_PATH) -> dict[str, Any]:
    spec_path = Path(path)
    try:
        parsed = yaml.load(
            spec_path.read_text(encoding="utf-8"), Loader=_UniqueKeySafeLoader
        )
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise FunctionalClearCachePrototypeError(
            f"cannot load cache prototype StageSpec: {exc}"
        ) from exc
    spec = json.loads(canonical_json_bytes(dict(_mapping(parsed, "StageSpec"))))
    validate_spec(spec)
    for name, record in spec["source_pins"].items():
        source = ROOT / record["path"]
        if source.is_symlink() or not source.is_file():
            raise FunctionalClearCachePrototypeError(
                f"pinned prototype source is absent or unsafe: {name}"
            )
        if _sha256_file(source) != record["sha256"]:
            raise FunctionalClearCachePrototypeError(
                f"pinned prototype source changed: {name}"
            )
    return spec


@dataclass(slots=True)
class CacheStatistics:
    batch_calls: int = 0
    cleared_value_count: int = 0
    factorization_requests: int = 0
    factorization_misses: int = 0
    lcm_requests: int = 0
    lcm_misses: int = 0
    multiplier_requests: int = 0
    multiplier_misses: int = 0
    polynomial_multiply_add_count: int = 0


@dataclass(frozen=True, slots=True)
class _DenominatorRecord:
    key: str
    denominator: Any
    factors: tuple[tuple[str, int], ...]


@dataclass(frozen=True, slots=True)
class _PreparedClear:
    value: baseline.FactoredChartRationalSum
    signature: tuple[tuple[str, int], ...]
    denominators: tuple[_DenominatorRecord, ...]


class ProfileFunctionalClearCache:
    """Exact cache scoped to one profile and one fresh process."""

    def __init__(self, profile_id: str, factor_caps: Mapping[str, int]) -> None:
        if profile_id not in PROFILE_IDS:
            raise FunctionalClearCachePrototypeError(
                f"unknown cache profile: {profile_id}"
            )
        registered = set(registered_chart_alphabet())
        caps = dict(_mapping(factor_caps, "functional factor caps"))
        if set(caps) != registered or any(
            type(power) is not int or power < 0 for power in caps.values()
        ):
            raise FunctionalClearCachePrototypeError(
                "functional factor-cap registry changed"
            )
        self.profile_id = profile_id
        self.factor_caps = dict(sorted(caps.items()))
        self.context: Any | None = None
        self.factor_by_text: dict[str, Any] = {}
        self.denominator_cache: dict[str, _DenominatorRecord] = {}
        self.lcm_cache: dict[tuple[tuple[str, int], ...], Any] = {}
        self.multiplier_cache: dict[
            tuple[tuple[tuple[str, int], ...], str], Any
        ] = {}
        self.statistics = CacheStatistics()

    def _require_context(self, context: Any) -> None:
        if self.context is None:
            self.context = context
        elif self.context != context:
            raise FunctionalClearCachePrototypeError(
                "one profile cache received multiple polynomial contexts"
            )

    def _factor_denominator(self, denominator: Any) -> _DenominatorRecord:
        self._require_context(denominator.context())
        self.statistics.factorization_requests += 1
        if not denominator:
            raise ZeroDivisionError("zero functional denominator")
        key = _poly_text(denominator)
        cached = self.denominator_cache.get(key)
        if cached is not None:
            if cached.denominator != denominator:
                raise FunctionalClearCachePrototypeError(
                    "canonical denominator text collision"
                )
            return cached
        self.statistics.factorization_misses += 1
        _constant, raw_factors = denominator.factor()
        factors = []
        reconstructed = denominator.context().constant(1)
        for factor, raw_power in raw_factors:
            monic = factor / factor.leading_coefficient()
            text = _poly_text(monic)
            power = int(raw_power)
            if text not in self.factor_caps:
                raise FunctionalClearCachePrototypeError(
                    f"denominator left registered alphabet: {text}"
                )
            if power > self.factor_caps[text]:
                raise FunctionalClearCachePrototypeError(
                    f"denominator exceeded registered cap: {text}"
                )
            existing = self.factor_by_text.get(text)
            if existing is not None and existing != monic:
                raise FunctionalClearCachePrototypeError(
                    "canonical factor text collision"
                )
            self.factor_by_text[text] = monic
            factors.append((text, power))
            reconstructed *= monic**power
        if reconstructed != denominator:
            raise FunctionalClearCachePrototypeError(
                "functional denominator is not normalized monic factor product"
            )
        record = _DenominatorRecord(
            key=key,
            denominator=denominator,
            factors=tuple(sorted(factors)),
        )
        self.denominator_cache[key] = record
        return record

    def _prepare(self, value: baseline.FactoredChartRationalSum) -> _PreparedClear:
        if not isinstance(value, baseline.FactoredChartRationalSum):
            raise FunctionalClearCachePrototypeError(
                "cache input must be a factored chart rational sum"
            )
        self._require_context(value.context)
        observed: dict[str, int] = {}
        denominators = []
        for term in value.terms:
            if term.numerator.context() != value.context:
                raise FunctionalClearCachePrototypeError(
                    "functional numerator context changed"
                )
            record = self._factor_denominator(term.denominator)
            denominators.append(record)
            for text, power in record.factors:
                observed[text] = max(observed.get(text, 0), power)
        return _PreparedClear(
            value=value,
            signature=tuple(sorted(observed.items())),
            denominators=tuple(denominators),
        )

    def _lcm(self, signature: tuple[tuple[str, int], ...]) -> Any:
        self.statistics.lcm_requests += 1
        cached = self.lcm_cache.get(signature)
        if cached is not None:
            return cached
        self.statistics.lcm_misses += 1
        if self.context is None:
            raise FunctionalClearCachePrototypeError("cache context is absent")
        lcm = self.context.constant(1)
        for text, power in signature:
            if text not in self.factor_by_text or power > self.factor_caps[text]:
                raise FunctionalClearCachePrototypeError(
                    "LCM signature left the registered cache"
                )
            lcm *= self.factor_by_text[text] ** power
        self.lcm_cache[signature] = lcm
        return lcm

    def _multiplier(
        self,
        signature: tuple[tuple[str, int], ...],
        record: _DenominatorRecord,
        lcm: Any,
    ) -> Any:
        self.statistics.multiplier_requests += 1
        key = (signature, record.key)
        cached = self.multiplier_cache.get(key)
        if cached is not None:
            if cached * record.denominator != lcm:
                raise FunctionalClearCachePrototypeError(
                    "cached denominator multiplier changed"
                )
            return cached
        self.statistics.multiplier_misses += 1
        multiplier = lcm / record.denominator
        if multiplier * record.denominator != lcm:
            raise FunctionalClearCachePrototypeError(
                "functional denominator does not divide observed LCM"
            )
        self.multiplier_cache[key] = multiplier
        return multiplier

    def clear_batch(
        self,
        values: Mapping[str, baseline.FactoredChartRationalSum],
    ) -> dict[str, baseline.ClearedChartRational]:
        rows = _mapping(values, "batch clear values")
        if not rows:
            raise FunctionalClearCachePrototypeError("batch clear values are empty")
        prepared = {label: self._prepare(value) for label, value in rows.items()}
        self.statistics.batch_calls += 1
        self.statistics.cleared_value_count += len(prepared)
        output: dict[str, baseline.ClearedChartRational] = {}
        for label, row in prepared.items():
            lcm = self._lcm(row.signature)
            numerator = row.value.context.constant(0)
            for term, denominator in zip(row.value.terms, row.denominators):
                multiplier = self._multiplier(row.signature, denominator, lcm)
                numerator += term.numerator * multiplier
                self.statistics.polynomial_multiply_add_count += 1
            observed = dict(row.signature)
            output[label] = baseline.ClearedChartRational(
                numerator=numerator,
                denominator=lcm,
                factor_powers=tuple(
                    (text, observed.get(text, 0)) for text in self.factor_caps
                ),
            )
        return output

    def clear_one(
        self,
        value: baseline.FactoredChartRationalSum,
    ) -> baseline.ClearedChartRational:
        return self.clear_batch({"value": value})["value"]


def _cleared_payload(value: baseline.ClearedChartRational) -> dict[str, Any]:
    return {
        "numerator": _poly_text(value.numerator),
        "denominator": _poly_text(value.denominator),
        "factor_powers": [list(item) for item in value.factor_powers],
        "canonical_fraction": value.canonical_fraction().payload(),
    }


def compare_batch_with_baseline(
    *,
    profile_id: str,
    factor_caps: Mapping[str, int],
    values: Mapping[str, baseline.FactoredChartRationalSum],
    repeats: int = 2,
) -> dict[str, Any]:
    """Run small exact baseline/prototype clears and report resource diagnostics."""

    if type(repeats) is not int or not 1 <= repeats <= 8:
        raise FunctionalClearCachePrototypeError("prototype repeats must be 1..8")
    rows = _mapping(values, "equivalence batch")
    target_modules_before = [
        name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules
    ]
    if target_modules_before:
        raise FunctionalClearCachePrototypeError(
            f"target module loaded before cache prototype: {target_modules_before}"
        )
    baseline_started = perf_counter()
    baseline_outputs: dict[str, baseline.ClearedChartRational] = {}
    for _ in range(repeats):
        baseline_outputs = {
            label: value.cleared(factor_caps=factor_caps)
            for label, value in rows.items()
        }
    baseline_seconds = perf_counter() - baseline_started
    cache = ProfileFunctionalClearCache(profile_id, factor_caps)
    prototype_started = perf_counter()
    prototype_outputs: dict[str, baseline.ClearedChartRational] = {}
    for _ in range(repeats):
        prototype_outputs = cache.clear_batch(rows)
    prototype_seconds = perf_counter() - prototype_started
    baseline_payload = {
        label: _cleared_payload(value) for label, value in baseline_outputs.items()
    }
    prototype_payload = {
        label: _cleared_payload(value) for label, value in prototype_outputs.items()
    }
    baseline_bytes = canonical_json_bytes(baseline_payload)
    prototype_bytes = canonical_json_bytes(prototype_payload)
    if baseline_payload != prototype_payload or baseline_bytes != prototype_bytes:
        raise FunctionalClearCachePrototypeError(
            "cached batch clear differs from exact baseline bytes"
        )
    target_modules_after = [
        name for name in FORBIDDEN_TARGET_MODULES if name in sys.modules
    ]
    if target_modules_after:
        raise FunctionalClearCachePrototypeError(
            f"cache prototype imported a target: {target_modules_after}"
        )
    baseline_factorization_requests = repeats * sum(
        len(value.terms) for value in rows.values()
    )
    return {
        "ok": True,
        "stage_id": STAGE_ID,
        "status": "EXACT_SMALL_BATCH_EQUIVALENCE_VERIFIED",
        "profile_id": profile_id,
        "labels": list(rows),
        "repeat_count": repeats,
        "baseline_canonical_bytes_sha256": sha256(baseline_bytes).hexdigest(),
        "prototype_canonical_bytes_sha256": sha256(prototype_bytes).hexdigest(),
        "canonical_payload_root_sha256": canonical_json_hash(prototype_payload),
        "exact_numerator_denominator_factor_powers_and_fraction_equal": True,
        "baseline_wall_seconds": baseline_seconds,
        "prototype_wall_seconds": prototype_seconds,
        "observed_wall_speedup_ratio": (
            baseline_seconds / prototype_seconds if prototype_seconds else None
        ),
        "baseline_factorization_request_count": baseline_factorization_requests,
        "cache_statistics": asdict(cache.statistics),
        "process_maxrss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "resource_diagnostics_are_not_promotion_evidence": True,
        "full_31_graph_profile_executed": False,
        "target_modules_imported": False,
        "formal_CAS_written": False,
        "replace_active_successor_authorized": False,
    }


def _factored_sum(
    context: Any,
    entries: Sequence[tuple[Any, Any]],
) -> baseline.FactoredChartRationalSum:
    accumulator = baseline.ChartRationalAccumulator(context)
    for numerator, denominator in entries:
        accumulator.add(numerator, denominator)
    return accumulator.freeze()


def synthetic_probe_inputs() -> tuple[
    dict[str, int], dict[str, baseline.FactoredChartRationalSum]
]:
    """Return tiny registered-alphabet sums with shared denominators."""

    context = baseline._chart_context()
    x, y, z, a, b = context.gens()
    caps = {text: 4 for text in registered_chart_alphabet()}
    denominator_a = a
    denominator_x = x
    denominator_ax = a * x
    values = {
        "epsilon^-2": _factored_sum(
            context,
            (
                (x + y + 1, denominator_a),
                (z - b, denominator_ax),
                (a + 2, denominator_x),
            ),
        ),
        "L_s12": _factored_sum(
            context,
            (
                (2 * x - y, denominator_a),
                (b + 3, denominator_ax),
            ),
        ),
        "finite": _factored_sum(
            context,
            (
                (x * y + z, denominator_x),
                (a * b - 1, denominator_ax),
                (x - z, denominator_a),
            ),
        ),
    }
    return caps, values


def real_H1_registered_denominator_probe_inputs() -> tuple[
    dict[str, int],
    dict[str, baseline.FactoredChartRationalSum],
    dict[str, Any],
]:
    """Build light sums from the real H1 source-denominator registry.

    This reads and factors the registered profile denominator but does not
    extract any graph, construct a master map, or execute the 31-graph stream.
    """

    profile_id = REAL_PROBE_PROFILE
    registry = build_source_denominator_registry(profile_id)
    caps = baseline.derive_functional_factor_caps(profile_id)
    denominator = registry.global_denominator
    context = denominator.context()
    if context.nvars() != 5:
        raise FunctionalClearCachePrototypeError(
            "real H1 source denominator left the five-variable chart"
        )
    _constant, raw_factors = denominator.factor()
    factors = sorted(
        (
            (factor / factor.leading_coefficient(), int(power))
            for factor, power in raw_factors
        ),
        key=lambda item: _poly_text(item[0]),
    )
    if len(factors) < 3:
        raise FunctionalClearCachePrototypeError(
            "real H1 source denominator has fewer than three factors"
        )
    selected = [factor for factor, _power in factors[:3]]
    selected_text = [_poly_text(factor) for factor in selected]
    if any(text not in caps or caps[text] < 1 for text in selected_text):
        raise FunctionalClearCachePrototypeError(
            "real H1 factor is absent from functional caps"
        )
    first, second, third = selected
    x, y, z, a, b = context.gens()
    denominator_first = first
    denominator_pair = first * second
    denominator_other_pair = second * third
    values = {
        "epsilon^-2": _factored_sum(
            context,
            (
                (x + 2 * y - a, denominator_first),
                (z + b + 1, denominator_pair),
                (x * z - y, denominator_other_pair),
            ),
        ),
        "epsilon^-1": _factored_sum(
            context,
            (
                (a * x + b, denominator_pair),
                (y - z + 2, denominator_first),
            ),
        ),
        "L_s12": _factored_sum(
            context,
            (
                (x * y + a, denominator_pair),
                (z * b - 3, denominator_other_pair),
            ),
        ),
        "L_s23": _factored_sum(
            context,
            (
                (x + z, denominator_first),
                (a + b, denominator_other_pair),
            ),
        ),
        "finite": _factored_sum(
            context,
            (
                (x * y * z + 1, denominator_pair),
                (a * b + x, denominator_other_pair),
                (y + z, denominator_first),
            ),
        ),
    }
    metadata = {
        "profile_id": profile_id,
        "source_denominator_sha256": canonical_json_hash(
            {"denominator": _poly_text(denominator)}
        ),
        "source_denominator_factor_count": len(factors),
        "selected_real_factor_texts": selected_text,
        "factor_caps_sha256": canonical_json_hash(caps),
        "graph_stream_executed": False,
    }
    return caps, values, metadata


def run_synthetic_equivalence_probe(*, repeats: int = 3) -> dict[str, Any]:
    caps, values = synthetic_probe_inputs()
    return compare_batch_with_baseline(
        profile_id=REAL_PROBE_PROFILE,
        factor_caps=caps,
        values=values,
        repeats=repeats,
    )


def run_real_H1_lightweight_equivalence_probe(
    *,
    authorize_real_lightweight_probe: bool = False,
    repeats: int = 3,
) -> dict[str, Any]:
    if authorize_real_lightweight_probe is not True:
        raise FunctionalClearCachePrototypeError(
            "real lightweight H1 probe requires explicit authorization"
        )
    caps, values, metadata = real_H1_registered_denominator_probe_inputs()
    result = compare_batch_with_baseline(
        profile_id=REAL_PROBE_PROFILE,
        factor_caps=caps,
        values=values,
        repeats=repeats,
    )
    return {**result, "real_profile_probe": metadata}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("status", "synthetic-equivalence", "real-H1-lightweight"),
    )
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC_PATH)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--authorize-real-lightweight-probe", action="store_true")
    arguments = parser.parse_args(argv)
    spec = load_spec(arguments.spec)
    if arguments.command == "status":
        result = {
            "stage_id": STAGE_ID,
            "status": STATUS,
            "spec_sha256": _sha256_file(arguments.spec),
            "full_profile_execution_authorized": False,
            "formal_artifact_write_authorized": False,
            "replace_active_successor_authorized": False,
        }
    elif arguments.command == "synthetic-equivalence":
        result = run_synthetic_equivalence_probe(repeats=arguments.repeats)
    else:
        result = run_real_H1_lightweight_equivalence_probe(
            authorize_real_lightweight_probe=(
                arguments.authorize_real_lightweight_probe
            ),
            repeats=arguments.repeats,
        )
    if spec["authorization"]["replace_active_successor_authorized"] is not False:
        raise FunctionalClearCachePrototypeError("prototype promotion gate changed")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = [
    "DEFAULT_SPEC_PATH",
    "FunctionalClearCachePrototypeError",
    "ProfileFunctionalClearCache",
    "REAL_PROBE_PROFILE",
    "STAGE_ID",
    "STATUS",
    "compare_batch_with_baseline",
    "load_spec",
    "main",
    "real_H1_registered_denominator_probe_inputs",
    "run_real_H1_lightweight_equivalence_probe",
    "run_synthetic_equivalence_probe",
    "synthetic_probe_inputs",
    "validate_spec",
]
