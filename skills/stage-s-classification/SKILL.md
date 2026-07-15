---
name: stage-s-classification
description: Classify the homogeneous freedom that remains after the main exact BCJ constraints, with explicit quotient and full-space representatives. Use when a solve closes only up to a kernel, when Stage-S residual directions must be interpreted, or when publishing a canonical representative and complete kernel basis.
---

# Stage-S Classification

## Procedure

1. State the ambient ordered basis and every constraint included before computing a kernel.
2. Compute the affine particular solution and homogeneous kernel over the exact domain.
3. Separate quotient-null, generalized-gauge, surface-term, cut-blind, and amplitude-visible directions using explicit maps.
4. Choose a canonical representative with a documented pivot or minimization convention.
5. Lift quotient vectors to the full basis and verify projection back to the original classes.
6. Prove completeness by rank-nullity and by checking linear independence of the published basis.

## Reporting

Publish the canonical representative, ordered kernel vectors, coordinate bridge, matrix ranks, dimension formula, and hashes. A statement such as “207-dimensional kernel” must always name the full or quotient ambient dimension and the exact constraint matrix whose nullity is 207.

Do not equate residual numerator freedom with distinct amplitudes until the amplitude map has been evaluated.
