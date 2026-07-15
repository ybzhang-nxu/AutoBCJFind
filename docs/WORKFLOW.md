# AutobcjFind workflow

AutobcjFind documents three related workflows at different release levels:

- **v0.1 compact checks** verify the public affine demos, local release integrity, the
  Q-sector golden replay, and checked-in compact records;
- **v0.2 full reconstruction and replay** will rebuild the affine numerator family, its
  rational lift, and its independent validation data from a DOI-bound production
  payload; and
- **constraint search** changes an ansatz, quotient, routing, or cut schedule in
  response to exact left- and right-kernel diagnostics.

All three use the same principles of ordered exact inputs, canonical diagnostics,
content addressing, and replay.  The public core supports the compact affine-demo
`kind/payload/parents` envelope and the paper-level
`artifact_type/stage_spec_hash/skill_id/upstream_hashes/diagnostic_payload` envelope;
the compatible scientific layer retains its established bundle schema.  Search history
helps discover a state.  The v0.1 Git snapshot exposes selected records but does not
contain a dependency-closed graph for a standalone replay of the full five-point
production calculation.

## Public reference loop

The `autobcjfind` package provides a small end-to-end implementation of the exact
feedback loop.  Its StageSpec already contains an affine matrix \(A\), target \(b\),
and a finite catalogue of allowed row or column refinements.  The reference harness:

1. loads and hashes the rational StageSpec;
2. computes exact RREF and the right kernel, plus normalized left-obstruction witnesses
   when the system is inconsistent;
3. selects a deterministic typed skill;
4. creates a new immutable StageSpec;
5. records StageSpec, diagnostic, proposal, and run artifacts; and
6. accepts a consistent state with no right-kernel freedom.

That final condition is the reference demo policy.  It is not the five-point paper's
completion rule: the five-point cut system retains a 207-dimensional kernel, which is
classified by the declared observable-equivalence map and then sent to independent
validation.

The two checked-in examples are
[`stagespec_left_obstruction.yaml`](../examples/stagespec_left_obstruction.yaml) and
[`stagespec_right_kernel.yaml`](../examples/stagespec_right_kernel.yaml).  The public
entry points are [`models.py`](../src/autobcjfind/models.py),
[`exact.py`](../src/autobcjfind/exact.py),
[`skills.py`](../src/autobcjfind/skills.py), and
[`harness.py`](../src/autobcjfind/harness.py).  Their expected transitions and tamper
checks are exercised by
[`test_public_harness.py`](../tests/test_public_harness.py).

The full five-point workflow compiles its physics data into the same affine diagnostic
pattern, then adds modular arithmetic, quotient closure, rational lift, sealed
validation, and downstream amplitude checks.

### Paper-level quotient-aware contract

[`research.py`](../src/autobcjfind/research.py) exposes the generic v3 contract directly:

1. load and hash an immutable `ScientificCharter`;
2. load a complete `ResearchStageSpec` and verify its `charter_hash`;
3. bind the compiler output as `CompiledProblem(A,b;S;T)`;
4. cross-check the exact coefficient field, canonical basis order, compiler/routing
   IDs, contact sectors, cut/test schedules, and quotient implementation;
5. compute the affine diagnostic, complete left kernel and \(L^Tb\), used-equation
   residuals, every image `S(K)`, the held-out particular residual, and every held-out
   kernel residual; and
6. accept only when consistency, complete-kernel classification, and independent tests
   all pass.

The checked-in example deliberately retains a one-dimensional right kernel and reaches
`quotient-accepted`, demonstrating that this decision does not require `ker(A)=0`.
Run it with `autobcjfind evaluate-research` as shown in the top-level README.  The
schemas and negative/tamper tests are in [`schemas`](../schemas/) and
[`test_research_contract.py`](../tests/test_research_contract.py).
For an imported diagnostic, call `quotient_aware_accept` with its charter, stage, and
compiled problem; the verifier enforces charter admissibility and recomputes the exact
record rather than trusting stored residuals.

## 1. Fix the scientific charter

Following v3 Secs. 1, 3, and 4, start by declaring an immutable scientific charter:

1. the amplitude or integrand object to reconstruct;
2. the ansatz space and power counting;
3. the equivalence relation under which two representatives are identified;
4. graph, color, trace, routing, and sign conventions;
5. the target construction and allowed exact backends; and
6. closure and independent-validation predicates.

For the five-point numerator, the checked-in starting points include
[`full_basis_quotient_5pt.yaml`](../specs/research/full_basis_quotient_5pt.yaml),
[`graph_color_registry_5pt.yaml`](../specs/research/graph_color_registry_5pt.yaml), and
[`layered_full_numerator_production_5pt.yaml`](../specs/research/layered_full_numerator_production_5pt.yaml).
The Q-sector replay uses
[`5pt_Q_survival.yaml`](../specs/research/5pt_Q_survival.yaml) and
[`5pt_Q_survival_full.yaml`](../specs/research/5pt_Q_survival_full.yaml).

The mutable StageSpec records ordered inputs rather than directory patterns.
Coordinate order, graph names, row order, primes, seeds, and \(D_s\) values are part of
the state.  Version 0.1 implements the generic charter and complete field set as
`ScientificCharter` and `ResearchStageSpec`; full five-point stages still use
domain-specific YAML and validators.  The older public `StageSpec` is an
already-compiled rational-affine teaching projection.

The v1 charter declares an allowed canonical basis order, compiler/routing and quotient
implementations, contact sectors, cut rows, test rows, required completion checks, and
the equality field.  The reference research evaluator implements `Q`; a different
field requires a new evaluator/schema version rather than a silent convention change.

## 2. Normalize and bind the state

Validate the StageSpec before compiling any matrix.  Normalization performs the
following operations:

- canonicalize mappings and numeric encodings;
- fix raw, standard, orbit, graph, and row identifiers;
- bind all upstream artifacts by type and SHA-256 content hash;
- bind compiler and evaluator versions;
- separate the mathematical `science_view` from machine scheduling data; and
- compute `science_hash` and the complete `stage_spec_hash` where supported.

The public affine loader and canonical `spec_hash` are in
[`models.py`](../src/autobcjfind/models.py), with rational normalization in
[`canonical.py`](../src/autobcjfind/canonical.py).  Charter, research-stage, and compiled
problem normalization are in [`research.py`](../src/autobcjfind/research.py).  The compact Q-sector loader remains
in [`spec.py`](../src/autobcj_minireplay/spec.py).  Production specifications are
validated by the corresponding stage module, for example
[`full_basis_quotient.py`](../src/autobcj_minireplay/full_basis_quotient.py),
[`layered_full_numerator_solver.py`](../src/autobcj_minireplay/layered_full_numerator_solver.py),
and [`layered_sealed_validation.py`](../src/autobcj_minireplay/layered_sealed_validation.py).

A state with a changed basis order, sign convention, prime schedule, target hash, or
acceptance predicate receives a new hash.

## 3. Compile the ansatz and coordinate maps

The five-point compiler proceeds in a fixed order.

1. Enumerate the contact-graded raw presentation from the ansatz and power counting.
2. Compute the quotient map \(\Phi\), choose the declared section \(s\), and verify
   \(\pi s=I\).
3. Construct the signed dihedral orbits and their expansion and collapse maps.
4. Generate graph descendants through the free-Lie compiler.
5. Bind graph, color, trace, denominator, and routing registries.
6. Emit the ordered basis and all coordinate maps as typed artifacts.

The implementation is split across
[`full_basis_quotient.py`](../src/autobcj_minireplay/full_basis_quotient.py),
[`full_basis_evaluator.py`](../src/autobcj_minireplay/full_basis_evaluator.py), and
[`graph_color_registry.py`](../src/autobcj_minireplay/graph_color_registry.py).
An independent basis audit is implemented in
[`full_basis_independent_audit.py`](../src/autobcj_minireplay/full_basis_independent_audit.py).

The expected five-point dimensions are checked as exact identities:

\[
17824=10724+7100, \qquad \dim V_{\mathrm{orb}}=1127.
\]

These counts describe the raw presentation, its standard quotient and presentation
kernel, and the signed-orbit master space.  They are structural compiler checks, not
sampling estimates.

## 4. Compile cut equations

For each declared cut family \(C\), compile

\[
A_C=R_C PJB,\qquad A_Cx=b_C.
\]

[`full_basis_cut_lhs.py`](../src/autobcj_minireplay/full_basis_cut_lhs.py) evaluates the
left-hand side in the frozen basis and routing.  The tree-side target is produced by an
independent target path.  The specification states which target backend is used and
which inputs it may read.

Rows are added in the M/B/T/D filtration described in paper Sec. 6.  Each layer stores:

- topology and sample identifiers;
- exact kinematics and field metadata;
- row and target hashes;
- cumulative rank and pivot order;
- bad-point classification; and
- its dependency on earlier layers.

The layered construction and scheduling logic are in
[`layered_full_numerator_solver.py`](../src/autobcj_minireplay/layered_full_numerator_solver.py)
and
[`layered_full_numerator_production.py`](../src/autobcj_minireplay/layered_full_numerator_production.py).

## 5. Evaluate exactly

Paper Sec. 4 and Appendix E define a production diagnostic containing

\[
\operatorname{rank}A,\quad
\operatorname{rank}[A\mid b],\quad
\ker A^T,\quad
\ker A,\quad
x_{\rm p},\quad
\rho_{\rm train},\quad
\rho_{\rm holdout}.
\]

The affine reference evaluator in [`exact.py`](../src/autobcjfind/exact.py) returns a
narrower `DiagnosticState`: matrix dimensions and iteration, `rank`,
`augmented_rank`, the augmented RREF, pivot columns, a particular point or `null`, the
ordered right kernel, and `left_obstructions`.  It constructs left-obstruction
witnesses only for an inconsistent system and normalizes each to \(\lambda^Tb=1\).
It does not return the complete left kernel for a consistent system, bad-point data,
primes, backend identity, or profile provenance.  `ResearchDiagnosticState` composes
that exact affine result with the complete left kernel and \(L^Tb\), \(Ax_p-b\),
\(AK\), `S(K)`, held-out particular residuals, held-out kernel residuals, and the
declared completion checks.  It checks rank--nullity and the canonical complete right
kernel before a quotient-aware decision.  Production diagnostics can extend this
generic record with sampling and backend details.

[`linear_algebra.py`](../src/autobcj_minireplay/linear_algebra.py) provides optimized
finite-field Python and python-flint backends.  The layered five-point solver adds
incremental and multi-right-hand-side routines, full production provenance, and the
residual contracts declared by its StageSpecs.

Every public solve records the fields of its schema and is parented by its StageSpec
artifact.  Every five-point production solve additionally records the prime, ordered
row and column identifiers, backend, pivots, free columns, solution convention, and
input hashes.  A floating-point rank is useful for profiling but does not satisfy a
closure predicate.

## 6. Use exact feedback

The next action follows directly from the diagnostic state.

### Inconsistent system

If

\[
\operatorname{rank}A < \operatorname{rank}[A\mid b],
\]

select a left-null witness \(\lambda\) with

\[
\lambda^T A=0,\qquad \lambda^Tb\ne0.
\]

Score candidate ansatz columns by their contraction with the witness.  A typed skill
may add the highest-value column family, revise a routing or sign convention, or audit
the target path.  The revised StageSpec is normalized and compiled as a new state.

### Consistent system with unresolved ambiguity

If the ranks agree but \(K=\ker A\) contains directions outside the declared quotient,
score candidate rows by \(\operatorname{rank}(rK)\).  Add rows that resolve the desired
directions, or define a quotient map and prove that the remaining directions vanish in
that quotient.

### Profile instability

If generic primes or kinematic profiles disagree on rank or pivot structure, classify
the affected point, generate a new exact profile, and repeat the affected layer.  The
old result remains an artifact with its diagnostic; it is not merged into a generic
claim.

### Closed reconstruction

When the declared rank and quotient predicates hold, freeze the complete input and
candidate hashes.  Later validation consumes those hashes and cannot change the
candidate.

The state transition is

\[
S_{t+1}=\operatorname{Normalize}(F_\sigma(S_t,d_t)).
\]

`F_\sigma` may be selected by a person or an agent.  The compiler and evaluator give
the transition its scientific meaning.

The reference implementations of the obstruction-column and kernel-row transformations
are in [`skills.py`](../src/autobcjfind/skills.py).  Their fixed-order selector is
[`RuleBasedAgent`](../src/autobcjfind/agent.py), and
[`IterativeHarness`](../src/autobcjfind/harness.py) records each transition as an
artifact chain.  Five-point skills use the same triggers with domain-specific columns,
rows, quotients, and validation contracts.

## 7. Reconstruct the rational affine family

The modular solution is put in canonical free-zero form.  With pivot set \(P\) and
free set \(F\), the particular solution has zero free coordinates and each ordered
kernel vector has one unit free coordinate.  This convention fixes the basis of the
207-dimensional kernel.

Run the same solve over the declared independent primes and \(D_s\) profiles.  Then:

1. audit rank, pivot, and free-column stability;
2. reconstruct the affine \(D_s\) dependence of the particular solution;
3. combine modular residues by the Chinese remainder theorem;
4. apply bounded rational reconstruction;
5. remap every rational value to every input prime; and
6. verify the exact affine equation.

The arithmetic primitives are in
[`rational_reconstruction.py`](../src/autobcj_minireplay/rational_reconstruction.py),
and the stage implementation is in
[`layered_qds_affine_lift.py`](../src/autobcj_minireplay/layered_qds_affine_lift.py).
The controlling specification is
[`layered_qds_affine_lift_5pt.yaml`](../specs/research/layered_qds_affine_lift_5pt.yaml).

The result has the form

\[
x(D_s)=x^{(0)}+D_s x^{(1)}+K\alpha,
\]

with ordered rational vectors and an ordered kernel matrix.

## 8. Run independent sealed validation

Validation starts from the frozen affine-family and compiler hashes.  It uses primes,
seeds, and target samples that were not used to determine the solution.  For every
validation row it checks

\[
A_{\rm val}x_{\rm p}=b_{\rm val},
\qquad
A_{\rm val}k_a=0\quad(a=1,\ldots,207).
\]

The implementation and replay verifier are in
[`layered_sealed_validation.py`](../src/autobcj_minireplay/layered_sealed_validation.py),
with the contract in
[`layered_sealed_validation_5pt.yaml`](../specs/research/layered_sealed_validation_5pt.yaml).
Validation artifacts are stored under
[`release/certificates/validation`](../release/certificates/validation/).

## 9. Classify the kernel in Stage--S

Apply the Stage--S map to every ordered kernel vector.  The proof separates generic
coefficient cancellation, route-scaleless rows, and the LSZ branch.  The accepted
result verifies

\[
\mathcal S k_a=0\qquad(a=1,\ldots,207)
\]

in the declared quotient.

The generic exact proof is implemented in
[`stage_s_generic_residual_theorem.py`](../src/autobcj_minireplay/stage_s_generic_residual_theorem.py),
using
[`stage_s_generic_residual_theorem_5pt.yaml`](../specs/research/stage_s_generic_residual_theorem_5pt.yaml).
Compact proof data are released under
[`release/certificates/stage-s`](../release/certificates/stage-s/).

## 10. Embed and validate representatives

A named numerator formula is compared only after the affine family is frozen.  Compile
the formula into the same 10,724-dimensional standard basis and 1,127-dimensional
orbit coordinates, then solve

\[
x_{\rm known}-x_{\rm p}=K(\alpha_0+D_s\alpha_1).
\]

The coordinate bridge is implemented in
[`full_basis_affine_candidate_current_formula_coordinate_bridge.py`](../src/autobcj_minireplay/full_basis_affine_candidate_current_formula_coordinate_bridge.py)
and configured by
[`full_basis_affine_candidate_current_formula_coordinate_bridge_5pt.yaml`](../specs/research/full_basis_affine_candidate_current_formula_coordinate_bridge_5pt.yaml).
Its compact certificates are in
[`release/certificates/representative`](../release/certificates/representative/).

Amplitude validation then proceeds through:

1. the regular source-integral map;
2. a declared canonical integral basis;
3. independent Kira and FIRE reductions where applicable;
4. helicity benchmarks;
5. factorization and soft limits; and
6. exact comparison of integration prescriptions.

Relevant entry points include
[`full_basis_regular_integrand_map.py`](../src/autobcj_minireplay/full_basis_regular_integrand_map.py),
[`integral_basis.py`](../src/autobcj_minireplay/integral_basis.py),
[`kira_explicit_reduction.py`](../src/autobcj_minireplay/kira_explicit_reduction.py),
and [`fire_independent_reduction.py`](../src/autobcj_minireplay/fire_independent_reduction.py).
Backend inputs are checked in under [`ibp/`](../ibp/).

## 11. Build a release bundle

The target archival promotion writes a closed, content-addressed artifact graph.  Its
complete form contains:

- normalized specifications and ordered conventions;
- basis, quotient, section, orbit, graph, color, cut, and source maps;
- \(x^{(0)}\), \(x^{(1)}\), and \(k_1,\ldots,k_{207}\);
- modular and rational reconstruction certificates;
- sealed validation and Stage--S proof records;
- representative and amplitude comparison certificates;
- the separately published manuscript's arXiv identifier, when available; and
- a manifest that binds every item by path, type, schema, size, and SHA-256 digest.

The public reference harness writes immutable JSON objects through
[`ArtifactStore`](../src/autobcjfind/artifacts.py).  The compatibility scientific store
adds StageSpec-bound envelopes and closed bundle manifests through
[`artifact_dag.py`](../src/autobcj_minireplay/artifact_dag.py).  Before publication,
[`release_preflight.py`](../scripts/release_preflight.py) checks repository layout,
large files, undeclared release objects, generated caches, local paths, credentials,
and vendor binaries.

For paper-level generic runs, `ResearchArtifactEnvelope` records `artifact_type`,
`schema_version`, `stage_spec_hash`, `skill_id`, sorted `upstream_hashes`, the complete
diagnostic payload, and `content_hash` exactly as specified in Appendix E.

The v0.1 compact material is under [`release/`](../release/).  It contains selected
certificates and sparse vectors, not the complete graph listed above.  The approximately
13 GB production archive is deferred to v0.2, when it must be deposited under an
immutable version DOI and bound to the source release by exact byte sizes and checksums
as specified in [ARTIFACTS.md](ARTIFACTS.md).

## 12. Verify and replay

The following operations define the complete replay target for v0.2:

1. verify schemas, versions, checksums, and dependency closure;
2. rebuild quotient, orbit, graph, cut, and Stage--S maps from fixed specifications;
3. recompute ranks, affine coordinates, rational remapping, and exact residuals; and
4. repeat the compact verification in a fresh process and compare canonical outputs.

In v0.1, the Q-sector compatibility replay is implemented by
[`replay.py`](../src/autobcj_minireplay/replay.py), with a golden bundle in
[`examples/golden/q5`](../examples/golden/q5/).  Production stage modules provide their
own strict replay functions for use when their recorded inputs are available.  The
public-core deterministic and tamper behavior is
covered by [`test_public_harness.py`](../tests/test_public_harness.py) and
[`test_research_contract.py`](../tests/test_research_contract.py); repository
release hygiene is covered by
[`test_release_hygiene.py`](../tests/test_release_hygiene.py).  Replay consumes explicit
hashes and artifact types; it does not depend on the order in which a search found them.

Appendix F states the following complete reader-check target:

\[
\begin{aligned}
&\operatorname{rank}A=920,\qquad AK=0,\qquad K_F=I_{207},\\
&A(x^{(0)}+D_sx^{(1)})=b(D_s),\\
&\text{CRT uniqueness and exact modular remapping},\\
&\mathcal S k_a=0\quad(a=1,\ldots,207),\\
&x_{\rm known}-x_{\rm p}=K(\alpha_0+D_s\alpha_1),\\
&C_{\rm direct\Delta}(d)\ne0.
\end{aligned}
\]

Version 0.1 exposes compact records for these claims but does not include every ordered
matrix, upstream root, proof ledger, and reduction table needed to recompute this entire
sequence from primary inputs.  Consequently v0.1 does not promise a standalone full
replay.  The v0.2 release must bind the deferred files before describing the complete
sequence as locally or externally reproducible.

## Resource scheduling

Exact row reduction and symbolic canonicalization are CPU- and memory-bound.  The
workflow uses physical cores, one numerical-library thread per serial worker, immutable
cache objects, and fixed worker launch records.  Independent primes, profiles, and
validation jobs may run concurrently when memory permits.  High-memory symbolic or
row-reduction stages run with reserved headroom.

Scheduling changes belong to the execution view.  Scientific row order, seed records,
canonical pivots, and output serialization remain fixed across schedules.

## Completion criteria

A production stage is scientifically complete internally when all of the following
hold:

- its normalized specification and ordered upstream hashes are available;
- compilation and exact evaluation satisfy the declared closure predicate;
- every promoted artifact validates against its schema and content hash;
- the artifact graph is closed and acyclic;
- independent validation satisfies its frozen contract;
- a fresh-process replay produces the same canonical scientific outputs; and
- externally hosted inputs, if any, have a published version DOI, byte size, and
  verified SHA-256 digest.

These internal criteria do not imply that all inputs have been published in v0.1.  A
public full-replay claim additionally requires the v0.2 version DOI, exact archive and
per-file checksums, and dependency-closed manifest.  The mapping from these steps to
v3 Secs. 1--9 and Apps. A--G is given in [PAPER_MAP.md](PAPER_MAP.md).
