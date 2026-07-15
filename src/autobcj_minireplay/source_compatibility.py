"""Audited compatibility views for source-pinned historical certificates.

Two shared low-level modules gained the nonadjacent-MHV API after the
all-plus and single-minus certificates had frozen their source hashes.  The
extensions are deliberately additive, but a raw live-file hash cannot express
that fact.  This module records the exact inverse edits and accepts an evolved
file only when those edits reconstruct the byte-for-byte historical source.

This is not a generic repinning escape hatch: every old hash, current hash,
filename, replacement and replacement multiplicity is fixed below.  Any other
change remains a hard failure.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
from typing import Final


class SourceCompatibilityError(ValueError):
    """Raised when a live source is not an audited extension of a frozen one."""


@dataclass(frozen=True)
class FrozenSourceView:
    compatibility_id: str
    filename: str
    frozen_sha256: str
    live_sha256: str
    audited_extended_sha256: str
    inverse_edit_sha256: str
    live_file_is_exact_frozen_source: bool
    audited_extension_was_reversed: bool

    def payload(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class _Contract:
    compatibility_id: str
    filename: str
    frozen_sha256: str
    extended_sha256: str
    inverse_replacements: tuple[tuple[str, str], ...]

    @property
    def inverse_edit_sha256(self) -> str:
        payload = {
            "compatibility_id": self.compatibility_id,
            "filename": self.filename,
            "frozen_sha256": self.frozen_sha256,
            "extended_sha256": self.extended_sha256,
            "inverse_replacements": [list(pair) for pair in self.inverse_replacements],
        }
        encoded = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


_HELICITY_NEW = '''def parke_taylor_mhv(
    point: SpinorPoint, negative_legs: Sequence[int] = (0, 1)
) -> int:
    """Return the exact color-ordered five-point MHV tree numerator ratio.

    ``negative_legs`` uses zero-based external labels.  Keeping the negative
    pair explicit makes the certified kinematic API usable for both adjacent
    and nonadjacent MHV channels without changing the legacy ``12`` wrapper.
    """

    pair = tuple(negative_legs)
    if len(pair) != 2 or len(set(pair)) != 2 or any(leg not in range(5) for leg in pair):
        raise HelicityKinematicsError("MHV Parke--Taylor requires two distinct five-point legs")
    prime = point.prime
    value = pow(angle_bracket(point, pair[0], pair[1]), 4, prime)
    for left, right in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 0)):
        value = value * pow(angle_bracket(point, left, right), -1, prime) % prime
    return value


def parke_taylor_mhv_12(point: SpinorPoint) -> int:
    """Legacy adjacent-MHV wrapper for negative legs 1 and 2."""

    return parke_taylor_mhv(point, (0, 1))
'''

_HELICITY_OLD = '''def parke_taylor_mhv_12(point: SpinorPoint) -> int:
    prime = point.prime
    value = pow(angle_bracket(point, 0, 1), 4, prime)
    for left, right in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 0)):
        value = value * pow(angle_bracket(point, left, right), -1, prime) % prime
    return value
'''

_PROFILE_STATUS = (
    'STATUS = "AFFINE_R12345_RING_BASIS_COEFFICIENT_VERIFIED_NOT_PARTIAL_'
    'AMPLITUDE_EXTERNAL_BUBBLE_AND_IBP_PENDING"\n'
)

_CONTRACTS: Final[tuple[_Contract, ...]] = (
    _Contract(
        compatibility_id="helicity-kinematics-nonadjacent-mhv-additive-v1",
        filename="helicity_kinematics.py",
        frozen_sha256="0b20ce67c17e19b9ce36fee42311e3c4ac687135570123e70829d88406e3ff4d",
        extended_sha256="b770fa0d641d979adc9c489421791a35b164aa55269b789fbbe1314c987974ee",
        inverse_replacements=(
            (_HELICITY_NEW, _HELICITY_OLD),
            ('    "parke_taylor_mhv",\n', ""),
        ),
    ),
    _Contract(
        compatibility_id="amplitude-profile-nonadjacent-mhv-additive-v1",
        filename="amplitude_profile_integrand_family.py",
        frozen_sha256="67347bc7d53e8421e4e0f5503eb97f6a41aa06f7e90691e2a7ced43d8bff16d7",
        extended_sha256="9780540ab0476bd2974ddb3bafef89b72b16f4552b55877dd262c9cc28023e70",
        inverse_replacements=(
            (
                _PROFILE_STATUS
                + 'PROFILE_STAGE_ID = "5pt-amplitude-profile-integrand-family-v1"\n'
                + "MHV_NONADJACENT_TEN_POINT_PROFILE_STAGE_ID = (\n"
                + '    "5pt-amplitude-profile-integrand-family-mhv-nonadjacent-10point-v1"\n'
                + ")\n",
                _PROFILE_STATUS,
            ),
            (
                '    if root["stage_id"] not in {\n'
                "        PROFILE_STAGE_ID,\n"
                "        MHV_NONADJACENT_TEN_POINT_PROFILE_STAGE_ID,\n"
                "    }:\n",
                '    if root["stage_id"] != "5pt-amplitude-profile-integrand-family-v1":\n',
            ),
            (
                '        "mhv_adjacent": [-1, -1, 1, 1, 1],\n'
                '        "mhv_nonadjacent": [-1, 1, -1, 1, 1],\n',
                '        "mhv_adjacent": [-1, -1, 1, 1, 1],\n',
            ),
            (
                '            "v1 must use a certified all-plus, adjacent-MHV, or '
                'nonadjacent-MHV helicity vector"\n',
                '            "v1 must use a certified all-plus or adjacent-MHV '
                'helicity vector"\n',
            ),
            (
                '    if root["stage_id"] == MHV_NONADJACENT_TEN_POINT_PROFILE_STAGE_ID and (\n'
                '        target["helicity_id"] != "mhv_nonadjacent" or len(point_ids) != 10\n'
                "    ):\n"
                "        raise AmplitudeProfileIntegrandFamilyError(\n"
                '            "the nonadjacent-MHV ten-point instance requires its named '
                'helicity and ten points"\n'
                "        )\n",
                "",
            ),
            (
                '    "DEFAULT_SPEC_PATH",\n'
                '    "MHV_NONADJACENT_TEN_POINT_PROFILE_STAGE_ID",\n'
                '    "PROFILE_STAGE_ID",\n',
                '    "DEFAULT_SPEC_PATH",\n',
            ),
        ),
    ),
    _Contract(
        compatibility_id="gate1b-finite-historical-worker-compatibility-v1",
        filename="gate1b_euclidean_finite_smoke.py",
        frozen_sha256="c823e3b3951305229794652c5bf8dfb10c89d71aa895657b526c698876d5a110",
        extended_sha256="d03ed8eb403a28d464d6f373affa0b91540cca857fa298359361603d2d2b0000",
        inverse_replacements=(
            ("from .source_compatibility import frozen_source_sha256\n", ""),
            (
                '    expected_worker_hash = upstream["low_level_graph_worker"]["source_sha256"]\n'
                "    if not worker_path.is_file() or frozen_source_sha256(\n"
                "        worker_path, expected_worker_hash\n"
                "    ) != expected_worker_hash:\n",
                '    if not worker_path.is_file() or _sha256_file(worker_path) != '
                'upstream["low_level_graph_worker"]["source_sha256"]:\n',
            ),
            (
                '            "low_level_graph_worker_source_sha256": frozen_source_sha256(\n'
                "                worker_path, expected_worker_hash\n"
                "            ),\n",
                '            "low_level_graph_worker_source_sha256": '
                "_sha256_file(worker_path),\n",
            ),
        ),
    ),
    _Contract(
        compatibility_id="nonadjacent-mhv-benchmark-verifier-extension-v1",
        filename="nonadjacent_mhv_euclidean_finite_benchmark.py",
        frozen_sha256="94716907d4a3f6fe9d68e659340064924ee8edf911b896028828ddb6e19efd64",
        extended_sha256="3051ec4f19b32242148d7996dcab33cd6bb3de782bb4fbd797fe4e634a568d54",
        inverse_replacements=(
            (
                "HISTORICAL_PRODUCTION_SOURCE_SHA256 = (\n"
                '    "94716907d4a3f6fe9d68e659340064924ee8edf911b896028828ddb6e19efd64"\n'
                ")\n",
                "",
            ),
            (
                "    compatibility = importlib.import_module(\n"
                '        "autobcj_minireplay.source_compatibility"\n'
                "    )\n"
                "    historical_source_hash = compatibility.frozen_source_sha256(\n"
                "        source_path, HISTORICAL_PRODUCTION_SOURCE_SHA256\n"
                "    )\n",
                "",
            ),
            (
                '        "source_sha256": historical_source_hash,\n',
                '        "source_sha256": _sha256_file(source_path),\n',
            ),
            (
                "    compatibility = importlib.import_module(\n"
                '        "autobcj_minireplay.source_compatibility"\n'
                "    )\n"
                "    if not shared_path.is_file() or compatibility.frozen_source_sha256(\n"
                "        shared_path, expected_shared\n"
                "    ) != expected_shared:\n",
                "    if not shared_path.is_file() or _sha256_file(shared_path) != expected_shared:\n",
            ),
        ),
    ),
)

_BY_FROZEN_HASH: Final[dict[str, _Contract]] = {
    contract.frozen_sha256: contract for contract in _CONTRACTS
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reverse_audited_extension(live: bytes, contract: _Contract) -> bytes:
    try:
        text = live.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SourceCompatibilityError("audited Python source is not UTF-8") from exc
    for current, frozen in contract.inverse_replacements:
        count = text.count(current)
        if count != 1:
            raise SourceCompatibilityError(
                f"{contract.compatibility_id}: inverse edit matched {count} times, expected 1"
            )
        text = text.replace(current, frozen, 1)
    return text.encode("utf-8")


def verify_frozen_source_view(
    path: str | Path, expected_frozen_sha256: str
) -> FrozenSourceView:
    """Return an exact historical view or reject the live source.

    The live file may be the original frozen bytes, or exactly the one audited
    additive extension registered for that old hash.  No third hash is
    accepted, even if applying a subset of edits would happen to work.
    """

    source_path = Path(path)
    if not source_path.is_file():
        raise SourceCompatibilityError("source-pinned live file is missing")
    live = source_path.read_bytes()
    live_hash = _sha256(live)
    contract = _BY_FROZEN_HASH.get(expected_frozen_sha256)
    if live_hash == expected_frozen_sha256 and contract is None:
        return FrozenSourceView(
            compatibility_id="exact-live-source-pin-v1",
            filename=source_path.name,
            frozen_sha256=expected_frozen_sha256,
            live_sha256=live_hash,
            audited_extended_sha256=live_hash,
            inverse_edit_sha256=hashlib.sha256(
                b"SOURCE-COMPATIBILITY-EXACT-LIVE-PIN-v1"
            ).hexdigest(),
            live_file_is_exact_frozen_source=True,
            audited_extension_was_reversed=False,
        )
    if contract is None:
        raise SourceCompatibilityError("unregistered historical source hash")
    if source_path.name != contract.filename:
        raise SourceCompatibilityError(
            f"{contract.compatibility_id}: expected live file {contract.filename}"
        )
    if live_hash == contract.frozen_sha256:
        reversed_extension = False
    elif live_hash == contract.extended_sha256:
        reconstructed = _reverse_audited_extension(live, contract)
        reconstructed_hash = _sha256(reconstructed)
        if reconstructed_hash != contract.frozen_sha256:
            raise SourceCompatibilityError(
                f"{contract.compatibility_id}: inverse edit did not recover frozen bytes"
            )
        reversed_extension = True
    else:
        raise SourceCompatibilityError(
            f"{contract.compatibility_id}: unaudited live source hash {live_hash}"
        )
    return FrozenSourceView(
        compatibility_id=contract.compatibility_id,
        filename=contract.filename,
        frozen_sha256=contract.frozen_sha256,
        live_sha256=live_hash,
        audited_extended_sha256=contract.extended_sha256,
        inverse_edit_sha256=contract.inverse_edit_sha256,
        live_file_is_exact_frozen_source=not reversed_extension,
        audited_extension_was_reversed=reversed_extension,
    )


def frozen_source_sha256(path: str | Path, expected_frozen_sha256: str) -> str:
    """Return the frozen hash after the strict compatibility audit."""

    return verify_frozen_source_view(path, expected_frozen_sha256).frozen_sha256


__all__ = [
    "FrozenSourceView",
    "SourceCompatibilityError",
    "frozen_source_sha256",
    "verify_frozen_source_view",
]
