---
name: cut-visibility
description: Analyze which numerator directions are visible to a declared set of generalized cuts. Use when compiling cut equations, diagnosing cut-blind freedoms, selecting additional channels, or separating physical constraints from gauge and surface-term directions.
---

# Cut Visibility

## Procedure

1. Freeze cut definitions, state sums, graph embeddings, propagator conventions, and target normalization.
2. Compile the cut evaluation map on the current ordered basis.
3. Compute its exact rank and right kernel.
4. Intersect the blind subspace with Jacobi, symmetry, gauge, and quotient subspaces rather than labeling every blind direction physical.
5. Score candidate new cuts by the rank they add on the surviving ambiguity space.
6. Validate chosen cuts at independent exact kinematic points.

## Outputs

- Channel-to-row provenance.
- Visibility rank and a basis of cut-blind directions.
- Redundant and rank-adding channel sets.
- Recommended next cuts with their predicted exact rank gain.

Do not infer global equality from a single numerical cut sample. Use samples only to compile or probe a map whose final claims are checked exactly.
