"""Post-freeze-only BDK H1/H2 target adapter on the Phase-3 rational chart.

This module is intentionally outside the pretarget candidate import closure.
It may be imported only after all four current-formula candidate maps have
been content-addressed.  Importing it also opens the two isolated historical
target modules so their source provenance can be checked at that boundary.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from . import all_plus_benchmark as _all_plus_source
from . import single_minus_bdk_target as _single_minus_source
from .artifact_dag import canonical_json_hash
from .phase3_h1_h2_current_formula_rational_function_theorem import (
    MPolyFraction,
    PROFILE_IDS,
    Phase3H1H2TheoremError,
    build_spinor_chart,
    load_stage_spec,
)


TARGET_ADAPTER_ID = "5pt-phase3-h1-h2-post-freeze-bdk-chart-target-v1"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_target_provenance(candidate_freeze_sha256: str) -> dict[str, Any]:
    if (
        not isinstance(candidate_freeze_sha256, str)
        or len(candidate_freeze_sha256) != 64
        or any(character not in "0123456789abcdef" for character in candidate_freeze_sha256)
    ):
        raise Phase3H1H2TheoremError("target adapter requires a prior candidate freeze hash")
    spec = load_stage_spec()
    pins = spec["source_pins"]["post_freeze_target_sources"]
    live_paths = {
        "adapter": Path(__file__).resolve(),
        "all_plus_target": Path(_all_plus_source.__file__).resolve(),
        "single_minus_target": Path(_single_minus_source.__file__).resolve(),
    }
    live_hashes = {label: _sha256_file(path) for label, path in live_paths.items()}
    for label, digest in live_hashes.items():
        if digest != pins[label]["sha256"]:
            raise Phase3H1H2TheoremError(f"post-freeze target source changed: {label}")
    if not callable(_all_plus_source.all_plus_target):
        raise Phase3H1H2TheoremError("isolated all-plus target API is absent")
    if _single_minus_source.SOURCE != {
        "authors": "Z. Bern, L. Dixon, D. A. Kosower",
        "identifier": "hep-ph/9302280v1",
        "url": "https://arxiv.org/pdf/hep-ph/9302280v1",
        "pdf_sha256": "476f1e2fc9e27053b8753279e689618daf57d85f95a033ea9d169b228ccfe182",
        "equation": 4,
        "source_prefactor": "i/(48*pi^2)",
    }:
        raise Phase3H1H2TheoremError("isolated single-minus source binding changed")
    return {
        "adapter_id": TARGET_ADAPTER_ID,
        "candidate_freeze_sha256": candidate_freeze_sha256,
        "live_source_hashes": live_hashes,
        "all_plus_source_module": _all_plus_source.__name__,
        "all_plus_equations": [1, 2, 6],
        "single_minus_source_module": _single_minus_source.__name__,
        "single_minus_equation": 4,
        "pdf_sha256": _single_minus_source.SOURCE["pdf_sha256"],
        "opened_only_after_candidate_freeze": True,
    }


def target_fraction(profile_id: str) -> MPolyFraction:
    """Return the exact normalized BDK target on one declared chart."""

    if profile_id not in PROFILE_IDS:
        raise Phase3H1H2TheoremError(f"unknown H1/H2 profile: {profile_id}")
    helicity = profile_id.split("_", 1)[0]
    parity_swap = profile_id.endswith("parity_swap")
    chart = build_spinor_chart(parity_swap=parity_swap)
    angle = chart.angle
    square = chart.square
    sij = chart.sij

    if helicity == "H1":
        adjacent = [sij(index, (index + 1) % 5) for index in range(5)]
        even = sum(
            (adjacent[index] * adjacent[(index + 1) % 5] for index in range(5)),
            chart.zero,
        )
        epsilon_bdk = (
            square(0, 1) * angle(1, 2) * square(2, 3) * angle(3, 0)
            - angle(0, 1) * square(1, 2) * angle(2, 3) * square(3, 0)
        )
        parke_taylor = chart.one
        for index in range(5):
            parke_taylor *= angle(index, (index + 1) % 5)
        return MPolyFraction.make(even + epsilon_bdk, 6 * parke_taylor)

    one, two, three, four, five = range(5)
    outer_denominator = (
        square(one, two)
        * angle(two, three)
        * angle(three, four)
        * angle(four, five)
        * square(five, one)
    )
    first = (
        sij(two, three) + sij(three, four) + sij(four, five)
    ) * square(two, five) ** 2
    second = (
        square(two, four)
        * angle(four, three)
        * square(three, five)
        * square(two, five)
    )
    parenthesis = (
        MPolyFraction.make(
            angle(one, two) ** 2
            * angle(one, three) ** 2
            * square(two, three),
            angle(two, three),
        )
        + MPolyFraction.make(
            angle(one, three) ** 2
            * angle(one, four) ** 2
            * square(three, four),
            angle(three, four),
        )
        + MPolyFraction.make(
            angle(one, four) ** 2
            * angle(one, five) ** 2
            * square(four, five),
            angle(four, five),
        )
    )
    ratio = MPolyFraction.make(
        square(one, two) * square(one, five),
        angle(one, two) * angle(one, five),
    )
    return (MPolyFraction.from_poly(first - second) - ratio * parenthesis) / (
        3 * outer_denominator
    )


TARGET_COMPLEXITY = {
    "H1_positive": {
        "numerator_term_count": 10,
        "denominator_term_count": 4,
        "numerator_total_degree": 6,
        "denominator_total_degree": 3,
        "numerator_multidegree": [2, 2, 2, 2, 2],
        "denominator_multidegree": [2, 2, 0, 0, 0],
    },
    "H1_parity_swap": {
        "numerator_term_count": 14,
        "denominator_term_count": 20,
        "numerator_total_degree": 6,
        "denominator_total_degree": 10,
        "numerator_multidegree": [2, 2, 2, 2, 2],
        "denominator_multidegree": [2, 2, 5, 3, 3],
    },
    "H2_positive": {
        "numerator_term_count": 55,
        "denominator_term_count": 62,
        "numerator_total_degree": 12,
        "denominator_total_degree": 10,
        "numerator_multidegree": [5, 3, 3, 3, 3],
        "denominator_multidegree": [5, 4, 2, 2, 2],
    },
    "H2_parity_swap": {
        "numerator_term_count": 62,
        "denominator_term_count": 29,
        "numerator_total_degree": 11,
        "denominator_total_degree": 14,
        "numerator_multidegree": [3, 3, 4, 4, 4],
        "denominator_multidegree": [3, 4, 6, 4, 4],
    },
}


def target_adapter_audit(candidate_freeze_sha256: str) -> dict[str, Any]:
    provenance = verify_target_provenance(candidate_freeze_sha256)
    records = {}
    for profile_id in PROFILE_IDS:
        payload = target_fraction(profile_id).payload()
        observed = {key: payload[key] for key in TARGET_COMPLEXITY[profile_id]}
        if observed != TARGET_COMPLEXITY[profile_id]:
            raise Phase3H1H2TheoremError(
                f"exact post-freeze BDK chart complexity changed for {profile_id}"
            )
        records[profile_id] = payload
    return {
        "schema_version": 1,
        "adapter_id": TARGET_ADAPTER_ID,
        "provenance": provenance,
        "profile_count": 4,
        "records": records,
        "records_sha256": canonical_json_hash(records),
    }


__all__ = [
    "TARGET_ADAPTER_ID",
    "TARGET_COMPLEXITY",
    "target_adapter_audit",
    "target_fraction",
    "verify_target_provenance",
]
