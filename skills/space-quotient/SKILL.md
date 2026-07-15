---
name: space-quotient
description: Construct and audit exact quotient spaces for BCJ numerator ansaetze, including surface-term or IBP reduction and full-to-quotient coordinate bridges. Use when redundant monomials inflate a solve, a quotient representative is needed, or a full-space kernel must be interpreted correctly.
---

# Exact Space Quotient

## Procedure

1. Freeze the ordered full basis and hash its definition.
2. Compile the declared redundancy relations over the exact coefficient domain.
3. Row-reduce with a deterministic pivot convention and choose quotient coordinates.
4. Build both maps when they exist: full-to-quotient projection and quotient-to-canonical-full section.
5. Check the identities on basis vectors and independent exact samples.
6. Report full dimension, relation rank, quotient dimension, and any torsion or prime-dependent rank behavior.

## Interpretation

Keep these objects distinct:

- A canonical representative is one selected lift of a quotient class.
- A kernel basis describes every homogeneous freedom left by the compiled constraints.
- The number of kernel vectors is the nullity in the stated coordinate space, not the number of physically different amplitudes.

Never quote a dimension without naming the ambient basis, coefficient field, and constraints used to obtain it.
