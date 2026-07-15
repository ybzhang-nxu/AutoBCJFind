"""Isolated post-freeze transcription of the published B1--B6 numerator.

This module is a target, not a production reconstruction dependency.  It is
opened lazily only after :mod:`phase4_b6_reference_pair` has persisted its
pre-target commitments.  In particular it does not import ``current_formula``,
``stage04i.five_point`` or ``stage04i.legacy_q_data``.

The eight tensor products below are a direct transcription of Eq. (B6) of
Cao--He--Zhang--Zhu, arXiv:2509.25129v1.  Equations (B1)--(B5) fix the common
sectors and their normalizations.  The versioned PDF is stored locally and
verified byte-for-byte before the target records are returned.
"""

from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from typing import Iterable, Mapping

from .artifact_dag import canonical_json_hash


ROOT = Path(__file__).resolve().parents[2]
SOURCE_PDF_PATH = ROOT / "references/cao-he-zhang-zhu-2509.25129v1.pdf"
SOURCE_PDF_SHA256 = (
    "69c3d1fafe31e77695982f78175785079919fc2527b3993792f924ff4685a220"
)
SOURCE_ARXIV = "2509.25129"
SOURCE_VERSION = "v1"
SOURCE_EQUATION_REFS = ("(B1)", "(B2)", "(B3)", "(B4)", "(B5)", "(B6)")

A_ROUTES = (1, 3, 4, 5)
B_ROUTES = (1, 2, 4, 5)
C_ROUTES = (1, 2, 3, 5)
Q_MONOMIALS = tuple(
    (a, b, c) for a in A_ROUTES for b in B_ROUTES for c in C_ROUTES
)

COMMON_COLUMN_NAMES = (
    "B1_C12345",
    "B4_C123_contact",
    "B6_F12_q45e3_contact",
    "B6_F23_q45e1_contact",
    "B6_F13_q45e2_contact",
)
Q_COLUMN_NAMES = tuple(
    f"B6_Q_A{a}B{b}C{c}_contact" for a, b, c in Q_MONOMIALS
)
DOUBLE_CONTACT_COLUMN_NAMES = (
    "B4_C1_double_contact",
    "B5_K3e1_double_contact",
    "B5_K5e1_double_contact",
)
COLUMN_NAMES = COMMON_COLUMN_NAMES + Q_COLUMN_NAMES + DOUBLE_CONTACT_COLUMN_NAMES
NON_Q_COLUMN_NAMES = COMMON_COLUMN_NAMES + DOUBLE_CONTACT_COLUMN_NAMES


# Each row is ``coefficient, A-linear form, B-linear form, C-linear form``.
# The route labels are the ell_i appearing literally in Eq. (B6).  Keeping
# the factorized eight-term form makes the target independent of the legacy
# 22-monomial expansion stored elsewhere in the package.
B6_Q_FACTORIZED_TERMS: tuple[
    tuple[int, Mapping[int, int], Mapping[int, int], Mapping[int, int]], ...
] = (
    (2, {4: 1, 5: 1, 1: -1}, {2: 1}, {3: 1}),
    (1, {1: 1}, {1: -1, 4: -1, 5: 2}, {3: 1}),
    (1, {4: 1, 5: -2}, {1: 1, 4: 1}, {3: 1}),
    (-2, {4: 1}, {2: 1}, {5: 1}),
    (2, {1: 1}, {2: 1}, {1: 1, 5: 1}),
    (2, {4: 1, 5: 1}, {2: 1}, {1: 1}),
    (-1, {1: 1}, {1: 1, 4: 1}, {1: 1, 5: -2}),
    (-1, {4: 1}, {1: 1, 4: 1, 5: -2}, {1: 1}),
)


class Phase4B6ReferenceTargetError(ValueError):
    """The isolated source or B1--B6 transcription changed."""


def _sha256_file(path: Path) -> str:
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError as exc:
        raise Phase4B6ReferenceTargetError(f"cannot hash source PDF: {exc}") from exc
    return digest.hexdigest()


def _expand_factorized_q() -> dict[tuple[int, int, int], int]:
    expanded: dict[tuple[int, int, int], int] = {}
    for coefficient, a_terms, b_terms, c_terms in B6_Q_FACTORIZED_TERMS:
        for a, a_coefficient in a_terms.items():
            for b, b_coefficient in b_terms.items():
                for c, c_coefficient in c_terms.items():
                    monomial = (a, b, c)
                    expanded[monomial] = expanded.get(monomial, 0) + (
                        coefficient * a_coefficient * b_coefficient * c_coefficient
                    )
    return {key: value for key, value in sorted(expanded.items()) if value}


def _fraction_record(name: str, value: Fraction) -> dict[str, int | str]:
    return {
        "name": name,
        "numerator": value.numerator,
        "denominator": value.denominator,
    }


def _reference_coefficients() -> tuple[tuple[str, Fraction], ...]:
    q = _expand_factorized_q()
    if len(q) != 22 or any(key not in Q_MONOMIALS for key in q):
        raise Phase4B6ReferenceTargetError(
            "the independent B6 transcription did not produce 22 physical monomials"
        )
    coefficients = {name: Fraction(0) for name in COLUMN_NAMES}
    coefficients.update(
        {
            "B1_C12345": Fraction(1),
            "B4_C123_contact": Fraction(-1, 4),
            "B6_F12_q45e3_contact": Fraction(1, 4),
            "B6_F23_q45e1_contact": Fraction(1, 4),
            "B6_F13_q45e2_contact": Fraction(-1, 4),
            "B4_C1_double_contact": Fraction(1, 16),
            "B5_K3e1_double_contact": Fraction(-1, 16),
            "B5_K5e1_double_contact": Fraction(-1, 16),
        }
    )
    for monomial, value in q.items():
        coefficients[
            f"B6_Q_A{monomial[0]}B{monomial[1]}C{monomial[2]}_contact"
        ] = Fraction(-value, 16)
    return tuple((name, coefficients[name]) for name in COLUMN_NAMES)


def build_b6_reference_target(
    pdf_path: str | Path = SOURCE_PDF_PATH,
) -> dict[str, object]:
    """Return the complete independently transcribed 72-column target."""

    resolved_pdf = Path(pdf_path).resolve(strict=True)
    if resolved_pdf != SOURCE_PDF_PATH.resolve(strict=True):
        raise Phase4B6ReferenceTargetError("the B6 source PDF path changed")
    observed_pdf_hash = _sha256_file(resolved_pdf)
    if observed_pdf_hash != SOURCE_PDF_SHA256:
        raise Phase4B6ReferenceTargetError("the B6 source PDF bytes changed")

    q = _expand_factorized_q()
    q_records = [[list(monomial), coefficient] for monomial, coefficient in q.items()]
    coefficients = _reference_coefficients()
    records = [_fraction_record(name, value) for name, value in coefficients]
    factorized_payload = [
        [
            coefficient,
            [[route, value] for route, value in sorted(a_terms.items())],
            [[route, value] for route, value in sorted(b_terms.items())],
            [[route, value] for route, value in sorted(c_terms.items())],
        ]
        for coefficient, a_terms, b_terms, c_terms in B6_Q_FACTORIZED_TERMS
    ]
    return {
        "schema_version": 1,
        "target_id": "cao-he-zhang-zhu-2509.25129v1-B1-B6-reference",
        "source": {
            "arxiv": SOURCE_ARXIV,
            "version": SOURCE_VERSION,
            "local_pdf_path": str(resolved_pdf.relative_to(ROOT)),
            "pdf_sha256": observed_pdf_hash,
            "equation_refs": list(SOURCE_EQUATION_REFS),
        },
        "column_count": len(COLUMN_NAMES),
        "q_column_count": len(Q_COLUMN_NAMES),
        "column_order": list(COLUMN_NAMES),
        "column_order_sha256": canonical_json_hash(list(COLUMN_NAMES)),
        "q_column_order": list(Q_COLUMN_NAMES),
        "q_column_order_sha256": canonical_json_hash(list(Q_COLUMN_NAMES)),
        "non_q_column_names": list(NON_Q_COLUMN_NAMES),
        "factorized_q_term_count": len(B6_Q_FACTORIZED_TERMS),
        "factorized_q_terms": factorized_payload,
        "factorized_q_terms_sha256": canonical_json_hash(factorized_payload),
        "expanded_q_nonzero_count": len(q_records),
        "expanded_q_records": q_records,
        "expanded_q_records_sha256": canonical_json_hash(q_records),
        "reference_coefficients": records,
        "reference_coefficients_sha256": canonical_json_hash(records),
        "transcription_boundary": {
            "legacy_q_data_imported": False,
            "five_point_q_known_imported": False,
            "current_formula_imported": False,
            "target_generated_from_runtime_reference_evaluator": False,
            "complete_B1_through_B6_reference_72_transcribed": True,
        },
    }


def coefficient_mapping(payload: Mapping[str, object]) -> dict[str, Fraction]:
    records = payload.get("reference_coefficients")
    if not isinstance(records, list):
        raise Phase4B6ReferenceTargetError("reference coefficient records are missing")
    result: dict[str, Fraction] = {}
    for raw in records:
        if not isinstance(raw, Mapping):
            raise Phase4B6ReferenceTargetError("reference coefficient record changed")
        name = raw.get("name")
        if not isinstance(name, str) or name in result:
            raise Phase4B6ReferenceTargetError("reference coefficient name changed")
        result[name] = Fraction(int(raw["numerator"]), int(raw["denominator"]))
    if tuple(result) != COLUMN_NAMES:
        raise Phase4B6ReferenceTargetError("reference coefficient order changed")
    return result


def reference_records() -> list[dict[str, int | str]]:
    """Convenience adapter used only after the lazy target gate opens."""

    return [
        _fraction_record(name, value) for name, value in _reference_coefficients()
    ]


__all__ = [
    "COLUMN_NAMES",
    "NON_Q_COLUMN_NAMES",
    "Phase4B6ReferenceTargetError",
    "Q_COLUMN_NAMES",
    "Q_MONOMIALS",
    "SOURCE_EQUATION_REFS",
    "SOURCE_PDF_PATH",
    "SOURCE_PDF_SHA256",
    "build_b6_reference_target",
    "coefficient_mapping",
    "reference_records",
]
