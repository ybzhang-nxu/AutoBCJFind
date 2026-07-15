---
name: symmetry-orbits
description: Compile relabeling symmetries into signed exact actions and orbit constraints for numerator ansaetze. Use when reducing an ansatz by automorphisms, checking closure under permutations, resolving stabilizer signs, or generating symmetry-complete constraints.
---

# Symmetry Orbits

## Procedure

1. Specify each generator as an action on legs, loop momenta, graph orientation, and basis monomials.
2. Compose generators exactly and enumerate orbits with deterministic representatives.
3. Compute stabilizers and their sign characters before eliminating coefficients.
4. Compile orbit relations into sparse exact rows.
5. Check group relations and closure on every retained basis element.
6. Compare ranks before and after symmetry reduction and record fixed-point cancellations.

## Failure Modes

- A missing minus sign from graph orientation can create a false inconsistency.
- A relabeling that shifts loop momentum is not a plain permutation of monomials.
- Sampling one representative without closing its orbit can produce an apparently successful but non-covariant solution.

Return the generator definitions, orbit table, stabilizers, relation matrix, and exact audit results.
