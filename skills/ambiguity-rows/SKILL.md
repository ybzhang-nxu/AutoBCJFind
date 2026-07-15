---
name: ambiguity-rows
description: Resolve underdetermined exact systems by using right-kernel directions to select discriminating constraints. Use when a consistent BCJ solve retains affine freedom, when two candidates agree on current cuts, or when the next row should be chosen for maximal exact information gain.
---

# Ambiguity-Guided Rows

For a consistent system `A x = b`, compute an exact basis `K` of `ker(A)`. Each column of `K` is a surviving ambiguity direction.

## Procedure

1. Classify kernel directions against gauge, surface-term, quotient, symmetry, and amplitude maps.
2. Generate admissible candidate rows from unused cuts, factorization channels, soft or collinear limits, automorphisms, or integration constraints.
3. Evaluate each row on `K` and retain rows with nonzero restriction.
4. Choose a small row set of maximal exact rank on the unresolved subspace.
5. Re-solve and report the nullity reduction.
6. If all admissible rows vanish on a direction, send it to `$stage-s-classification` rather than pretending it has been fixed.

Return typed `AddRow` proposals with row provenance, kernel action, predicted information gain, and exact post-checks.
