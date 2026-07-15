---
name: obstruction-columns
description: Diagnose inconsistent exact linear systems through left-kernel witnesses and propose admissible ansatz columns that can remove the obstruction. Use when rank(A) is smaller than rank([A|b]), a cut target lies outside the current image, or the numerator ansatz must be enlarged minimally.
---

# Obstruction-Guided Columns

For a system `A x = b`, find an exact left-null vector `y` with `y^T A = 0` and `y^T b != 0`. This is a certificate that the current ansatz cannot solve the stated constraints.

## Procedure

1. Minimize the witness support while preserving exact nonzero pairing with the target.
2. Map each supported row back to its physical and compiler provenance.
3. Generate only admissible new columns: permitted power counting, locality, symmetry, graph routing, and quotient class.
4. Require a proposed column `c` to satisfy `y^T c != 0`; otherwise it cannot remove this obstruction.
5. Add the smallest independent column set and recompute exact ranks.
6. Store failed proposals because they define explored negative information.

Never ask an agent to guess coefficients before the image obstruction is repaired. The output is a typed `AddColumn` proposal plus the exact witness and predicted rank effect.
