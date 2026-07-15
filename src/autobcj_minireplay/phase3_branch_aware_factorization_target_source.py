"""Static post-freeze coefficient transcription for factorization targets.

This module is intentionally data-only.  The production adapter loads it from
its pinned file path only after a prediction-freeze object has been created.
It performs no file, network, process, environment, clock, random, candidate,
or artifact access.  The returned records are rational coefficients in the
dedicated symbolic limit basis; the production adapter supplies the basis-atom
hashes after binding the frozen chart, sheet, scheme, and normalization data.

The three coefficients are the canonical leading-log grading of the universal
``exp(-epsilon Log(tau))`` factor through epsilon order zero.  They are a
formula transcription, not point values and not a benchmark lookup.
"""

from __future__ import annotations


ADAPTER_ID = "phase3-branch-aware-factorization-primary-transcription-v1"
PRIMARY_SOURCE_PDF_SHA256S = (
    "225feb116b6a3f892737bed95e58acbe62ba85caf5c102fb9bbfae0b775d1338",
    "5c56c38fbf721f0e320c8ab0d7b5a5e5f1ed3caa5a64a7dea8545c50cffdae03",
    "2aa4f4d721b079afec9b9b9d0480731946cbe71932685a1cd92643fa619ab11d",
    "2877cd6547aed22228d44e6701a2505802ef6bcf0431e4ad35d782e186fbffc5",
)

_NONZERO_LEADING_LOG = (
    (-2, 0, "one", 1, 1),
    (-1, 1, "one", -1, 1),
    (0, 2, "one", 1, 2),
)


def build_coefficient_skeletons(requests):
    """Return one immutable-shape coefficient skeleton per ordered request."""

    output = []
    for request in requests:
        forced_zero = request["forced_zero"]
        target_kind = request["expected_target_kind"]
        if forced_zero:
            coefficients = []
        else:
            coefficients = [
                {
                    "epsilon_order": epsilon_order,
                    "log_power": log_power,
                    "component": component,
                    "coefficient_numerator": numerator,
                    "coefficient_denominator": denominator,
                }
                for (
                    epsilon_order,
                    log_power,
                    component,
                    numerator,
                    denominator,
                ) in _NONZERO_LEADING_LOG
            ]
        output.append(
            {
                "request_ordinal": request["request_ordinal"],
                "request_id": request["request_id"],
                "expected_target_kind": target_kind,
                "coefficients": coefficients,
            }
        )
    return output


__all__ = [
    "ADAPTER_ID",
    "PRIMARY_SOURCE_PDF_SHA256S",
    "build_coefficient_skeletons",
]
