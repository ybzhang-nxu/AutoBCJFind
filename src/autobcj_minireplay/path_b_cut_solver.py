"""Answer-blind D-dimensional cut solver for a five-denominator graph oracle.

The solver consumes a sanitized point payload containing graph numerator
polynomials, denominator masks, tree/color prefactors, and an unweighted
candidate exponent dictionary.  It works directly in the five independent
inverse-propagator coordinates of a D-dimensional loop momentum.

Maximal sectors are extracted first.  Every lower-sector residue subtracts
all already reconstructed strict supersets before exact finite-field
interpolation.  Scale-free sectors are classified as a cut-invisible kernel
and never enter the fit.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
from typing import Any, Iterable, Mapping, Sequence

from .artifact_dag import canonical_json_hash
from .linear_algebra import rank_mod_prime, solve_affine_mod


STATUS = "D_DIMENSIONAL_REGULAR_CUT_COEFFICIENTS_EXTRACTED_KERNEL_UNREDUCED"

Exponent = tuple[int, int, int, int, int]
Sector = frozenset[int]


class PathBCutSolverError(ValueError):
    """Raised when an oracle schema or exact cut identity is inconsistent."""


class PathBCutSolverRankError(PathBCutSolverError):
    """Raised with the first adaptive-sampling rank obstruction."""

    def __init__(self, message: str, obstruction: Mapping[str, Any]):
        super().__init__(message)
        self.obstruction = dict(obstruction)


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise PathBCutSolverError(f"{label} must be a string-keyed mapping")
    return value


def _sequence(value: Any, label: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise PathBCutSolverError(f"{label} must be a sequence")
    return value


def _exact_keys(value: Mapping[str, Any], expected: set[str], label: str) -> None:
    missing = sorted(expected - set(value))
    extra = sorted(set(value) - expected)
    if missing or extra:
        raise PathBCutSolverError(
            f"{label} schema mismatch: missing={missing}, extra={extra}"
        )


def _indices(value: Any, label: str) -> Exponent:
    raw = list(_sequence(value, label))
    if len(raw) != 5 or any(type(entry) is not int for entry in raw):
        raise PathBCutSolverError(f"{label} must contain five integers")
    return tuple(raw)  # type: ignore[return-value]


def _support(indices: Exponent) -> Sector:
    return frozenset(position for position, power in enumerate(indices) if power > 0)


def _cyclically_adjacent_pair(sector: Sector) -> bool:
    if len(sector) != 2:
        return False
    left, right = sorted(sector)
    return (right - left) % 5 in {1, 4}


def classify_candidate(indices: Exponent) -> tuple[str, bool]:
    """Return ``(topology, cut_fitted)`` from the denominator support only."""

    positive = _support(indices)
    if any(indices[position] != 1 for position in positive):
        raise PathBCutSolverError("candidate denominator powers must be squarefree")
    count = len(positive)
    if count == 5:
        return "pentagon", True
    if count == 4:
        return "box", True
    if count == 3:
        return "triangle", True
    if count == 2:
        if _cyclically_adjacent_pair(positive):
            return "external_bubble", False
        return "massive_bubble", True
    if count == 1:
        return "tadpole", False
    return "polynomial_no_loop_denominator", False


def _validate_numerator_terms(value: Any, prime: int, label: str) -> None:
    terms = list(_sequence(value, label))
    previous: Exponent | None = None
    for position, raw in enumerate(terms):
        term = _mapping(raw, f"{label}[{position}]")
        _exact_keys(
            term,
            {"powers_Y1_to_Y5", "coefficient_mod_prime"},
            f"{label}[{position}]",
        )
        powers = _indices(term["powers_Y1_to_Y5"], "numerator powers")
        if any(power < 0 for power in powers):
            raise PathBCutSolverError("numerator polynomial powers must be nonnegative")
        if previous is not None and powers <= previous:
            raise PathBCutSolverError("numerator terms must be strictly ordered")
        previous = powers
        coefficient = term["coefficient_mod_prime"]
        if type(coefficient) is not int or not 0 < coefficient < prime:
            raise PathBCutSolverError("numerator coefficient is not a canonical nonzero residue")


def validate_cut_solver_point_input(data: Mapping[str, Any]) -> None:
    root = _mapping(data, "cut solver point input")
    _exact_keys(
        root,
        {
            "schema_version",
            "point_id",
            "parity_sheet",
            "prime",
            "u",
            "formal_D_spin",
            "candidate_exponents",
            "candidate_exponents_sha256",
            "graph_oracle",
            "sampling",
        },
        "cut solver point input",
    )
    if root["schema_version"] != 1:
        raise PathBCutSolverError("solver input schema_version must be 1")
    if not isinstance(root["point_id"], str) or root["parity_sheet"] not in {
        "positive",
        "negative",
    }:
        raise PathBCutSolverError("invalid certified point identity")
    prime = root["prime"]
    if type(prime) is not int or prime <= 2:
        raise PathBCutSolverError("an odd prime is required")
    if root["u"] != 2 or root["formal_D_spin"] != 4:
        raise PathBCutSolverError("Path B v1 is the u=2 profile")

    candidates = [_indices(value, "candidate exponent") for value in _sequence(
        root["candidate_exponents"], "candidate_exponents"
    )]
    if len(candidates) != 472 or candidates != sorted(set(candidates)):
        raise PathBCutSolverError("candidate dictionary must contain 472 ordered unique exponents")
    if root["candidate_exponents_sha256"] != canonical_json_hash(
        [list(indices) for indices in candidates]
    ):
        raise PathBCutSolverError("candidate exponent hash is stale")
    classifications = Counter(classify_candidate(indices)[0] for indices in candidates)
    if classifications != {
        "pentagon": 1,
        "box": 25,
        "triangle": 100,
        "massive_bubble": 50,
        "external_bubble": 100,
        "tadpole": 175,
        "polynomial_no_loop_denominator": 21,
    }:
        raise PathBCutSolverError("candidate topology inventory changed")

    oracle = _mapping(root["graph_oracle"], "graph_oracle")
    _exact_keys(
        oracle,
        {
            "graph_count",
            "regular_graph_count",
            "external_bubble_graph_count",
            "graphs",
            "graph_manifest_sha256",
        },
        "graph_oracle",
    )
    graphs = list(_sequence(oracle["graphs"], "graph_oracle.graphs"))
    if oracle["graph_count"] != len(graphs) or len(graphs) != 56:
        raise PathBCutSolverError("the sanitized oracle must retain all 56 graphs")
    graph_ids = set()
    status_counts: Counter[str] = Counter()
    for position, raw in enumerate(graphs):
        graph = _mapping(raw, f"graphs[{position}]")
        _exact_keys(
            graph,
            {
                "graph_id",
                "assembly_hash",
                "source_status",
                "denominator_indices_Y1_to_Y5_zero_based",
                "denominator_mask_Y1_to_Y5",
                "tree_and_color_prefactor_mod_prime",
                "prefactor_excludes_unresolved_external_factor",
                "external_leg",
                "numerator_terms",
                "numerator_sha256",
            },
            f"graphs[{position}]",
        )
        graph_id = graph["graph_id"]
        if not isinstance(graph_id, str) or graph_id in graph_ids:
            raise PathBCutSolverError("graph IDs must be unique strings")
        graph_ids.add(graph_id)
        status = graph["source_status"]
        if status not in {"REGULAR_SOURCE_GRAPH", "FORMAL_EXTERNAL_BUBBLE_RESIDUE_GRAPH"}:
            raise PathBCutSolverError("unexpected graph source status")
        status_counts[status] += 1
        indices = list(
            _sequence(
                graph["denominator_indices_Y1_to_Y5_zero_based"],
                "graph denominator indices",
            )
        )
        if indices != sorted(set(indices)) or any(
            type(index) is not int or not 0 <= index < 5 for index in indices
        ):
            raise PathBCutSolverError("graph denominator indices are invalid")
        mask = list(_sequence(graph["denominator_mask_Y1_to_Y5"], "denominator mask"))
        if mask != [1 if index in indices else 0 for index in range(5)]:
            raise PathBCutSolverError("graph denominator mask disagrees with its indices")
        prefactor = graph["tree_and_color_prefactor_mod_prime"]
        if type(prefactor) is not int or not 0 <= prefactor < prime:
            raise PathBCutSolverError("graph prefactor is not a canonical field residue")
        _validate_numerator_terms(graph["numerator_terms"], prime, "numerator_terms")
        if graph["numerator_sha256"] != canonical_json_hash(graph["numerator_terms"]):
            raise PathBCutSolverError("graph numerator hash is stale")
        if status == "REGULAR_SOURCE_GRAPH":
            if graph["external_leg"] is not None or graph[
                "prefactor_excludes_unresolved_external_factor"
            ]:
                raise PathBCutSolverError("regular graph carries external-bubble metadata")
        else:
            if graph["external_leg"] not in range(1, 6) or graph[
                "prefactor_excludes_unresolved_external_factor"
            ] is not True:
                raise PathBCutSolverError("external-bubble graph lost its unresolved factor")
    if status_counts != {
        "REGULAR_SOURCE_GRAPH": 31,
        "FORMAL_EXTERNAL_BUBBLE_RESIDUE_GRAPH": 25,
    }:
        raise PathBCutSolverError("regular/external graph accounting changed")
    if oracle["regular_graph_count"] != 31 or oracle["external_bubble_graph_count"] != 25:
        raise PathBCutSolverError("oracle graph counts are stale")
    if oracle["graph_manifest_sha256"] != canonical_json_hash(graphs):
        raise PathBCutSolverError("graph oracle manifest hash is stale")

    sampling = _mapping(root["sampling"], "sampling")
    _exact_keys(
        sampling,
        {
            "training_namespace",
            "holdout_namespace",
            "fresh_holdouts_per_nonmaximal_sector",
            "adaptive_trial_limit_per_candidate",
        },
        "sampling",
    )
    if not all(
        isinstance(sampling[key], str) and sampling[key]
        for key in ("training_namespace", "holdout_namespace")
    ) or sampling["training_namespace"] == sampling["holdout_namespace"]:
        raise PathBCutSolverError("training and holdout namespaces must be distinct")
    if sampling["fresh_holdouts_per_nonmaximal_sector"] < 2:
        raise PathBCutSolverError("at least two fresh nonmaximal-sector holdouts are required")
    if sampling["adaptive_trial_limit_per_candidate"] < 16:
        raise PathBCutSolverError("adaptive sampling trial limit is too small")


def _monomial_value(powers: Exponent, values: Sequence[int], prime: int) -> int:
    result = 1
    for value, power in zip(values, powers):
        result = result * pow(value % prime, power, prime) % prime
    return result


def _numerator_value(terms: Sequence[Mapping[str, Any]], values: Sequence[int], prime: int) -> int:
    return sum(
        int(term["coefficient_mod_prime"])
        * _monomial_value(_indices(term["powers_Y1_to_Y5"], "numerator powers"), values, prime)
        for term in terms
    ) % prime


def _raw_graph_cut_residue(
    graphs: Sequence[Mapping[str, Any]], sector: Sector, values: Sequence[int], prime: int
) -> int:
    total = 0
    for graph in graphs:
        if graph["source_status"] != "REGULAR_SOURCE_GRAPH":
            continue
        denominator_set = frozenset(
            graph["denominator_indices_Y1_to_Y5_zero_based"]
        )
        if not sector <= denominator_set:
            continue
        denominator = 1
        for index in denominator_set - sector:
            denominator = denominator * values[index] % prime
        if denominator == 0:
            raise PathBCutSolverError("an uncut graph denominator vanished")
        numerator = _numerator_value(graph["numerator_terms"], values, prime)
        total = (
            total
            + graph["tree_and_color_prefactor_mod_prime"]
            * numerator
            * pow(denominator, -1, prime)
        ) % prime
    return total


def _source_cut_residue(
    indices: Exponent,
    coefficient: int,
    sector: Sector,
    values: Sequence[int],
    prime: int,
) -> int:
    if not sector <= _support(indices):
        return 0
    result = coefficient % prime
    for index in set(range(5)) - sector:
        result = result * pow(values[index], -indices[index], prime) % prime
    return result


def _sample_values(
    *,
    prime: int,
    point_id: str,
    sector: Sector,
    namespace: str,
    ordinal: int,
) -> tuple[int, int, int, int, int]:
    values = [0] * 5
    sector_label = ",".join(str(index) for index in sorted(sector))
    for index in set(range(5)) - sector:
        digest = hashlib.sha256(
            f"{namespace}|{point_id}|{sector_label}|{ordinal}|Y{index + 1}".encode(
                "ascii"
            )
        ).digest()
        values[index] = 1 + int.from_bytes(digest, "big") % (prime - 1)
    return tuple(values)  # type: ignore[return-value]


def _basis_row(
    basis: Sequence[Exponent], sector: Sector, values: Sequence[int], prime: int
) -> list[int]:
    return [
        _source_cut_residue(indices, 1, sector, values, prime)
        for indices in basis
    ]


def _select_full_rank_samples(
    *,
    basis: Sequence[Exponent],
    sector: Sector,
    point_id: str,
    prime: int,
    namespace: str,
    trial_limit_per_candidate: int,
) -> tuple[list[tuple[int, int, int, int, int]], list[list[int]], dict[str, Any] | None, int]:
    values: list[tuple[int, int, int, int, int]] = []
    rows: list[list[int]] = []
    first_rejection: dict[str, Any] | None = None
    trial = 0
    limit = max(1, len(basis)) * trial_limit_per_candidate
    while len(rows) < len(basis) and trial < limit:
        sample = _sample_values(
            prime=prime,
            point_id=point_id,
            sector=sector,
            namespace=namespace,
            ordinal=trial,
        )
        row = _basis_row(basis, sector, sample, prime)
        previous_rank = len(rows)
        candidate_rank = rank_mod_prime(rows + [row], prime, backend="auto")
        if candidate_rank > previous_rank:
            values.append(sample)
            rows.append(row)
        elif first_rejection is None:
            transpose = [
                [rows[row_index][column] for row_index in range(len(rows))]
                for column in range(len(basis))
            ]
            dependence, dependence_kernel, _ = solve_affine_mod(
                transpose,
                row,
                prime,
                variable_count=len(rows),
                backend="auto",
            )
            left_relation = dependence + [prime - 1]
            augmented_rows = rows + [row]
            if any(
                sum(
                    coefficient * augmented_rows[row_index][column]
                    for row_index, coefficient in enumerate(left_relation)
                )
                % prime
                for column in range(len(basis))
            ):
                raise PathBCutSolverError("failed to construct a rejected-row left relation")
            first_rejection = {
                "trial_ordinal": trial,
                "Y1_to_Y5": list(sample),
                "rank_before": previous_rank,
                "rank_after": candidate_rank,
                "row_sha256": canonical_json_hash(row),
                "left_null_relation_existing_rows_then_rejected": left_relation,
                "left_relation_sha256": canonical_json_hash(left_relation),
                "row_span_solution_kernel_dimension": len(dependence_kernel),
            }
        trial += 1
    if len(rows) != len(basis):
        obstruction = {
            "sector_indices_zero_based": sorted(sector),
            "candidate_count": len(basis),
            "achieved_rank": len(rows),
            "trial_count": trial,
            "first_rejected_sample": first_rejection,
            "sampling_adjustment_exhausted": True,
        }
        raise PathBCutSolverRankError(
            "adaptive legal cut sampling did not reach full column rank", obstruction
        )
    return values, rows, first_rejection, trial


def _layer_id(sector: Sector) -> str:
    return {
        5: "pentuple",
        4: "quadruple",
        3: "triple",
        2: "nonadjacent_double",
    }[len(sector)]


def _kernel_witness(indices: Exponent, topology: str) -> dict[str, Any]:
    positive = sorted(_support(indices))
    if topology == "external_bubble":
        left, right = positive
        if not _cyclically_adjacent_pair(frozenset(positive)):
            raise PathBCutSolverError("external bubble is not adjacent")
        separation = (right - left) % 5
        external_leg = right if separation == 1 else left
        reason = "two propagators differ by one massless external momentum"
        witness = {
            "massless_external_leg_zero_based": external_leg,
            "propagator_separation_squared": 0,
        }
    elif topology == "tadpole":
        reason = "one denominator can be shifted to ell^2 and has no nonzero scale"
        witness = {"single_positive_denominator_zero_based": positive[0]}
    elif topology == "polynomial_no_loop_denominator":
        reason = "no loop denominator supplies a scale in dimensional regularization"
        witness = {"positive_denominator_count": 0}
    else:  # pragma: no cover - guarded by caller
        raise PathBCutSolverError("requested a kernel witness for a fitted sector")
    return {
        "indices": list(indices),
        "topology": topology,
        "positive_denominator_positions_zero_based": positive,
        "cut_fitted": False,
        "independent_scale_witness": {
            "method": "denominator_support_and_massless_adjacent_separation",
            "reason": reason,
            **witness,
            "nonzero_denominator_scale_count": 0,
            "dimensional_regularization_zero_expected": True,
        },
    }


def solve_cut_solver_point(data: Mapping[str, Any]) -> dict[str, Any]:
    """Recover all non-scaleless source weights from one graph oracle."""

    validate_cut_solver_point_input(data)
    prime = data["prime"]
    point_id = data["point_id"]
    candidates = [_indices(value, "candidate exponent") for value in data["candidate_exponents"]]
    graphs = list(data["graph_oracle"]["graphs"])
    fitted_by_sector: dict[Sector, list[Exponent]] = defaultdict(list)
    kernel_records = []
    for indices in candidates:
        topology, fitted = classify_candidate(indices)
        if fitted:
            fitted_by_sector[_support(indices)].append(indices)
        else:
            kernel_records.append(_kernel_witness(indices, topology))
    for basis in fitted_by_sector.values():
        basis.sort()
    if len(fitted_by_sector) != 21 or sum(map(len, fitted_by_sector.values())) != 176:
        raise PathBCutSolverError("the fitted candidate sectors are not 1+5+10+5")
    if len(kernel_records) != 296:
        raise PathBCutSolverError("the cut-invisible kernel must contain 296 candidates")

    recovered: dict[Exponent, int] = {}
    sector_payloads = []
    sampling = data["sampling"]
    for sector in sorted(fitted_by_sector, key=lambda item: (-len(item), tuple(item))):
        basis = fitted_by_sector[sector]
        samples, matrix, first_rejection, trial_count = _select_full_rank_samples(
            basis=basis,
            sector=sector,
            point_id=point_id,
            prime=prime,
            namespace=sampling["training_namespace"],
            trial_limit_per_candidate=sampling["adaptive_trial_limit_per_candidate"],
        )
        targets = []
        sample_payloads = []
        for ordinal, (values, row) in enumerate(zip(samples, matrix)):
            raw_residue = _raw_graph_cut_residue(graphs, sector, values, prime)
            higher = sum(
                _source_cut_residue(indices, coefficient, sector, values, prime)
                for indices, coefficient in recovered.items()
                if sector < _support(indices)
            ) % prime
            target = (raw_residue - higher) % prime
            targets.append(target)
            record = {
                "sample_ordinal": ordinal,
                "Y1_to_Y5": list(values),
                "raw_graph_residue_mod_prime": raw_residue,
                "higher_sector_subtraction_mod_prime": higher,
                "subtracted_target_mod_prime": target,
                "basis_row_sha256": canonical_json_hash(row),
            }
            record["sample_sha256"] = canonical_json_hash(record)
            sample_payloads.append(record)
        solution, kernel, pivots = solve_affine_mod(
            matrix, targets, prime, variable_count=len(basis), backend="auto"
        )
        matrix_rank = rank_mod_prime(matrix, prime, backend="auto")
        if kernel or pivots != list(range(len(basis))) or matrix_rank != len(basis):
            raise PathBCutSolverError("selected interpolation matrix is not uniquely solvable")
        recovered.update(zip(basis, solution))
        weights = [
            {"indices": list(indices), "weight_mod_prime": coefficient}
            for indices, coefficient in zip(basis, solution)
        ]
        sector_payloads.append(
            {
                "layer_id": _layer_id(sector),
                "cut_denominator_indices_zero_based": sorted(sector),
                "uncut_Y_indices_zero_based": sorted(set(range(5)) - sector),
                "candidate_count": len(basis),
                "candidate_exponents": [list(indices) for indices in basis],
                "matrix_shape": [len(matrix), len(basis)],
                "matrix_rank": matrix_rank,
                "matrix_sha256": canonical_json_hash(matrix),
                "training_sample_count": len(samples),
                "adaptive_trial_count": trial_count,
                "first_rejected_rank_obstruction": first_rejection,
                "training_samples": sample_payloads,
                "recovered_weights": weights,
                "recovered_weight_sha256": canonical_json_hash(weights),
                "higher_sectors_subtracted_before_solve": True,
            }
        )

    if len(recovered) != 176:
        raise PathBCutSolverError("coefficient extraction did not recover 176 sources")
    recovered_payload = [
        {"indices": list(indices), "weight_mod_prime": recovered[indices]}
        for indices in sorted(recovered)
    ]

    holdout_records = []
    for sector in sorted(fitted_by_sector, key=lambda item: (-len(item), tuple(item))):
        holdout_count = (
            1
            if len(sector) == 5
            else sampling["fresh_holdouts_per_nonmaximal_sector"]
        )
        for ordinal in range(holdout_count):
            values = _sample_values(
                prime=prime,
                point_id=point_id,
                sector=sector,
                namespace=sampling["holdout_namespace"],
                ordinal=ordinal,
            )
            raw_residue = _raw_graph_cut_residue(graphs, sector, values, prime)
            reconstructed = sum(
                _source_cut_residue(indices, coefficient, sector, values, prime)
                for indices, coefficient in recovered.items()
                if sector <= _support(indices)
            ) % prime
            residual = (raw_residue - reconstructed) % prime
            if residual:
                raise PathBCutSolverError(
                    f"fresh cut holdout failed for sector {sorted(sector)}"
                )
            record = {
                "layer_id": _layer_id(sector),
                "cut_denominator_indices_zero_based": sorted(sector),
                "holdout_ordinal": ordinal,
                "Y1_to_Y5": list(values),
                "raw_graph_residue_mod_prime": raw_residue,
                "reconstructed_residue_mod_prime": reconstructed,
                "residual_mod_prime": residual,
                "fresh_namespace_separated_from_training": True,
                "maximal_cut_has_no_free_Y_coordinate": len(sector) == 5,
            }
            record["holdout_sha256"] = canonical_json_hash(record)
            holdout_records.append(record)

    layer_payloads = []
    for layer in ("pentuple", "quadruple", "triple", "nonadjacent_double"):
        sectors = [record for record in sector_payloads if record["layer_id"] == layer]
        holdouts = [record for record in holdout_records if record["layer_id"] == layer]
        layer_payloads.append(
            {
                "layer_id": layer,
                "sector_count": len(sectors),
                "candidate_count": sum(record["candidate_count"] for record in sectors),
                "block_diagonal_rank": sum(record["matrix_rank"] for record in sectors),
                "training_sample_count": sum(
                    record["training_sample_count"] for record in sectors
                ),
                "adaptive_trial_count": sum(
                    record["adaptive_trial_count"] for record in sectors
                ),
                "rejected_rank_sample_count": sum(
                    record["adaptive_trial_count"] - record["training_sample_count"]
                    for record in sectors
                ),
                "sealed_holdout_sample_count": len(holdouts),
                "all_sector_matrices_full_column_rank": all(
                    record["matrix_rank"] == record["candidate_count"]
                    for record in sectors
                ),
                "sector_matrix_manifest_sha256": canonical_json_hash(
                    [
                        {
                            "cut": record["cut_denominator_indices_zero_based"],
                            "shape": record["matrix_shape"],
                            "rank": record["matrix_rank"],
                            "matrix_sha256": record["matrix_sha256"],
                        }
                        for record in sectors
                    ]
                ),
            }
        )

    kernel_counts = Counter(record["topology"] for record in kernel_records)
    return {
        "schema_version": 1,
        "status": STATUS,
        "point_id": point_id,
        "parity_sheet": data["parity_sheet"],
        "prime": prime,
        "profile": {
            "u": 2,
            "formal_D_spin": 4,
            "D_loop": "symbolic_D_dimensional_cut_coordinates",
        },
        "oracle_accounting": {
            "input_graph_count": 56,
            "regular_graphs_used": 31,
            "external_bubble_graphs_excluded_with_unresolved_factor": 25,
            "candidate_dictionary_count": 472,
            "fitted_source_count": 176,
            "cut_invisible_kernel_count": 296,
        },
        "cut_layers": layer_payloads,
        "sector_interpolations": sector_payloads,
        "sector_interpolation_manifest_sha256": canonical_json_hash(sector_payloads),
        "recovered_non_scaleless_source_weights": recovered_payload,
        "recovered_non_scaleless_weight_sha256": canonical_json_hash(recovered_payload),
        "cut_invisible_kernel": {
            "source_count": len(kernel_records),
            "topology_counts": dict(sorted(kernel_counts.items())),
            "sources": kernel_records,
            "independent_witness_manifest_sha256": canonical_json_hash(kernel_records),
            "weights_fitted": False,
            "IBP_zero_rows_consumed_by_solver": False,
        },
        "sealed_fresh_cut_holdouts": {
            "sample_count": len(holdout_records),
            "all_residuals_zero": True,
            "records": holdout_records,
            "holdout_manifest_sha256": canonical_json_hash(holdout_records),
        },
        "claim_boundary": {
            "graph_oracle_coefficients_extracted": True,
            "scaleless_kernel_reduced": False,
            "IBP_consumed": False,
            "external_graph_bubble_resolved": False,
            "integrated": False,
            "amplitude_claimed": False,
            "gate1_complete": False,
        },
    }


def solve_cut_solver_input(data: Mapping[str, Any]) -> dict[str, Any]:
    """Solve every point in a sanitized multi-point input payload."""

    root = _mapping(data, "multi-point cut solver input")
    _exact_keys(root, {"schema_version", "points"}, "multi-point cut solver input")
    if root["schema_version"] != 1:
        raise PathBCutSolverError("multi-point solver schema_version must be 1")
    points = list(_sequence(root["points"], "points"))
    if not points:
        raise PathBCutSolverError("at least one cut-solver point is required")
    results = [solve_cut_solver_point(_mapping(point, "point")) for point in points]
    if len({result["point_id"] for result in results}) != len(results):
        raise PathBCutSolverError("cut-solver point IDs must be unique")
    return {
        "schema_version": 1,
        "status": STATUS,
        "point_results": results,
        "point_result_manifest_sha256": canonical_json_hash(results),
        "aggregate": {
            "point_count": len(results),
            "recovered_non_scaleless_source_count": sum(
                result["oracle_accounting"]["fitted_source_count"]
                for result in results
            ),
            "cut_invisible_kernel_source_count": sum(
                result["oracle_accounting"]["cut_invisible_kernel_count"]
                for result in results
            ),
            "training_sample_count": sum(
                layer["training_sample_count"]
                for result in results
                for layer in result["cut_layers"]
            ),
            "sealed_holdout_sample_count": sum(
                result["sealed_fresh_cut_holdouts"]["sample_count"]
                for result in results
            ),
            "all_cut_matrices_full_rank": all(
                layer["all_sector_matrices_full_column_rank"]
                for result in results
                for layer in result["cut_layers"]
            ),
            "all_holdouts_passed": all(
                result["sealed_fresh_cut_holdouts"]["all_residuals_zero"]
                for result in results
            ),
        },
    }


__all__ = [
    "STATUS",
    "PathBCutSolverError",
    "PathBCutSolverRankError",
    "classify_candidate",
    "solve_cut_solver_input",
    "solve_cut_solver_point",
    "validate_cut_solver_point_input",
]
