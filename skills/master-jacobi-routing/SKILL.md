---
name: master-jacobi-routing
description: Canonicalize cubic-graph labels, signs, momentum routing, and Jacobi reduction to master numerators. Use when graph conventions disagree, Jacobi identities must be compiled into a linear map, or a BCJ ansatz needs a reproducible master-coordinate representation.
---

# Master and Jacobi Routing

## Procedure

1. Declare the external-leg ordering, all-outgoing momentum convention, loop-momentum origin, propagator order, and graph orientation.
2. Assign one canonical key to every cubic graph. Store any relabeling as a signed permutation, not an informal name.
3. Compile antisymmetry and Jacobi relations into an exact sparse matrix.
4. Select masters by exact row reduction with a fixed pivot order.
5. Express every graph numerator as a signed linear combination of masters.
6. Verify each Jacobi triple symbolically and on independent exact samples.

## Required Outputs

- Graph-to-master routing table.
- Exact Jacobi matrix and pivot convention.
- Rank, nullity, and rejected or duplicate graph labels.
- Hashes of the graph catalog and routing table.

Do not change routing conventions merely to repair a later cut. Surface a convention mismatch as a diagnostic so that the StageSpec change remains explicit.
