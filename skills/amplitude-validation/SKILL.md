---
name: amplitude-validation
description: Validate that reconstructed BCJ numerators produce the intended amplitude and that residual kernel directions are physically harmless or explicitly visible. Use after an exact numerator solve, before a publication claim, or when comparing canonical representatives across gauge choices.
---

# Amplitude Validation

## Procedure

1. Reconstruct the integrand from the graph numerators with frozen symmetry factors, color ordering, propagators, and signs.
2. Check the defining cuts at fresh exact kinematics not used for discovery.
3. Map each surviving kernel vector into the amplitude or canonical-integral basis.
4. Distinguish integrand-level equality, equality modulo surface terms, and equality only after integration.
5. Compare against an independent representation or known limit where available.
6. Store residuals and normalization conventions in a replayable certificate.

## Acceptance

Accept a physics claim only at the level demonstrated by the checks. Report failures by graph, cut, integral coefficient, or kernel direction; do not hide them in an aggregate norm.
