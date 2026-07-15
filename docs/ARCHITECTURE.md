# AutobcjFind architecture

AutobcjFind organizes exact inverse construction under a fixed scientific charter as a
sequence of normalized, mutable stage specifications.  The charter fixes the physical
objective, admissible representation class, conventions, equivalence relation, and
completion tests.  A stage selects the ordered ansatz, compiler, cut schedule, exact
arithmetic profile, coefficient-field identifier, and requested checks.  Scientific outputs are content-addressed;
the v0.1 Git snapshot contains selected compact records, while the dependency-closed
production payload required for standalone full replay is deferred to v0.2.

The public exact-refinement core is the `autobcjfind` package in
[`src/autobcjfind`](../src/autobcjfind/).  The five-point compiler, production solvers,
and released replay implementations remain under the compatibility import path
[`src/autobcj_minireplay`](../src/autobcj_minireplay/).  The historical package name is
kept so that existing scripts and released certificates continue to resolve their
recorded module paths.

## System layers

The repository has six layers.

| Layer | Responsibility | Current location |
|---|---|---|
| Public core | Scientific charter and research-stage contracts, exact `(A,b;S;T)` diagnostics, normalized affine demos, typed proposals, exact rational RREF, deterministic harnesses, and immutable artifacts | [`research.py`](../src/autobcjfind/research.py), [`models.py`](../src/autobcjfind/models.py), [`canonical.py`](../src/autobcjfind/canonical.py), [`exact.py`](../src/autobcjfind/exact.py), [`skills.py`](../src/autobcjfind/skills.py), [`agent.py`](../src/autobcjfind/agent.py), [`harness.py`](../src/autobcjfind/harness.py), [`artifacts.py`](../src/autobcjfind/artifacts.py) |
| Compatibility exact layer | Optimized finite-field solve, CRT/rational reconstruction, scientific artifact bundles, and compact replay | [`linear_algebra.py`](../src/autobcj_minireplay/linear_algebra.py), [`rational_reconstruction.py`](../src/autobcj_minireplay/rational_reconstruction.py), [`artifact_dag.py`](../src/autobcj_minireplay/artifact_dag.py), [`replay.py`](../src/autobcj_minireplay/replay.py) |
| Five-point compiler | Contact ansatz, quotient and section, signed orbit reduction, free-Lie descendants, graph registry, and cut-row construction | [`full_basis_quotient.py`](../src/autobcj_minireplay/full_basis_quotient.py), [`full_basis_evaluator.py`](../src/autobcj_minireplay/full_basis_evaluator.py), [`graph_color_registry.py`](../src/autobcj_minireplay/graph_color_registry.py), [`full_basis_cut_lhs.py`](../src/autobcj_minireplay/full_basis_cut_lhs.py) |
| Exact reconstruction | Layered equation assembly, rank closure, affine solve, rational lift, and sealed validation | [`layered_full_numerator_solver.py`](../src/autobcj_minireplay/layered_full_numerator_solver.py), [`layered_full_numerator_production.py`](../src/autobcj_minireplay/layered_full_numerator_production.py), [`layered_qds_affine_lift.py`](../src/autobcj_minireplay/layered_qds_affine_lift.py), [`layered_sealed_validation.py`](../src/autobcj_minireplay/layered_sealed_validation.py) |
| Downstream validation | Stage--S proof, source-integral maps, IBP interfaces, integral bases, helicity and factorization checks | [`stage_s_generic_residual_theorem.py`](../src/autobcj_minireplay/stage_s_generic_residual_theorem.py), [`full_basis_regular_integrand_map.py`](../src/autobcj_minireplay/full_basis_regular_integrand_map.py), [`integral_basis.py`](../src/autobcj_minireplay/integral_basis.py), [`kira_explicit_reduction.py`](../src/autobcj_minireplay/kira_explicit_reduction.py), [`fire_independent_reduction.py`](../src/autobcj_minireplay/fire_independent_reduction.py) |
| Search and transport | Rule-based and model-assisted proposal generation, command-line entry points, API transport, and packaged scientific skills | [`agent.py`](../src/autobcjfind/agent.py), [`cli.py`](../src/autobcjfind/cli.py), [`llm.py`](../src/autobcj_minireplay/llm.py), [`api.py`](../src/autobcj_minireplay/api.py), [`agents/`](../agents/), [`skills/`](../skills/) |

The public core is reusable outside the five-point problem and has executable examples
in [`examples/stagespec_left_obstruction.yaml`](../examples/stagespec_left_obstruction.yaml)
and [`examples/stagespec_right_kernel.yaml`](../examples/stagespec_right_kernel.yaml).
The paper-level contract is exercised by
[`scientific_charter_quotient_demo.yaml`](../examples/scientific_charter_quotient_demo.yaml),
[`research_stagespec_quotient_demo.yaml`](../examples/research_stagespec_quotient_demo.yaml),
and [`compiled_problem_quotient_demo.yaml`](../examples/compiled_problem_quotient_demo.yaml).
The compatibility exact layer and the remaining scientific modules carry the released
five-point implementation.

The reference `ResearchHarness` consumes a normalized, already compiled
`CompiledProblem`.  Hashes and cross-field checks bind that object to its declared
charter and stage, but v0.1 does not independently rerun or certify an arbitrary domain
compiler.  The five-point compiler regeneration path requires the production inputs
assigned to v0.2.

## Mathematical compiler

For a cut family \(C\), the reconstruction compiler constructs

\[
A_C = R_C P J B, \qquad A_C x=b_C.
\]

The factors have fixed meanings.

- \(B\) embeds ordered ansatz coordinates into the raw contact-graded presentation.
- \(J\) generates graph descendants through the free-Lie antisymmetry and Jacobi
  relations.
- \(P\) applies the quotient section and the signed dihedral orbit map.
- \(R_C\) evaluates the selected cut rows in the declared routing and target
  conventions.
- \(b_C\) is the independently evaluated tree-side target.

The compiler also emits the coordinate maps needed to move between raw, standard,
orbit, graph, and cut coordinates.  These maps are scientific outputs.  They are
ordered, hashed, and replayed with the solve.

The corresponding definitions are in manuscript Sec. 5, Eqs. `contact-ansatz`,
`quotient-section`, `orbit-master-ansatz`, and `free-lie-compiler`, and manuscript
Appendix E, Eq. `harness-compiled-state`.  The manuscript itself is maintained
separately for arXiv submission.

## Core data contracts

### StageSpec

A paper-level `StageSpec` is the canonical mutable description of one computational
state admitted by a separately fixed charter.  It contains or references:

- the charter hash, whose target and declared equivalence relation remain fixed;
- the exact coefficient-field identifier;
- basis, routing, sign, graph, and kinematic conventions;
- quotient maps and the ordered cut schedule;
- ordered input artifact hashes;
- primes, seeds, and \(D_s\) profiles;
- the resource profile used for that run;
- compiler and evaluator versions; and
- closure and independent-validation predicates.

[`research.py`](../src/autobcjfind/research.py) implements the generic paper-level
`ScientificCharter` and `ResearchStageSpec`.  The latter explicitly binds the charter,
coefficient field, active basis and contact sectors, compiler and routing IDs, cut and test schedules,
quotient implementation, ordered input hashes, primes, seeds, (D_s) samples,
resource limits, program versions, and completion checks.  Their JSON contracts are
[`scientific-charter.schema.json`](../schemas/scientific-charter.schema.json) and
[`research-stagespec.schema.json`](../schemas/research-stagespec.schema.json).

The older schema in [`models.py`](../src/autobcjfind/models.py) remains a compact exact
affine StageSpec with a rational matrix, target, and finite catalogue of refinements.  It
is the teaching harness contract after domain compilation, not an alias for
`ResearchStageSpec`.  Five-point YAML under [`specs/research`](../specs/research/) still
uses domain validators, while [`spec.py`](../src/autobcj_minireplay/spec.py) remains the
compact Q-sector loader.

Normalization fixes coordinate order, graph identifiers, signs, routing shifts, row
order, finite-field conventions, and JSON serialization.  Two descriptions of the
same state therefore produce identical normalized input.

For implementation and comparison, a StageSpec has two projections:

- `science_view`: the physical objective, mathematical conventions, maps, rows,
  arithmetic sampling, and acceptance predicates;
- `execution_view`: worker counts, CPU placement, cache directories, temporary paths,
  and other scheduling data.

Five-point production stages expose a scientific view and, where supported, a separate
execution view.  `science_hash` identifies the mathematical computation.
`stage_spec_hash` binds that view to compiler/evaluator versions and the declared
execution profile.  The public affine StageSpec v1 uses one `spec_hash`; execution
paths are not fields of that schema.

### Proposal

An agent or a person may propose a typed state change.  The public `Proposal` in
[`models.py`](../src/autobcjfind/models.py) supports `add_column`, `add_row`, and
`accept`, binds each action to a named skill, and stores exact rational coefficients.
The proposal artifact is parented by the diagnostic artifact that motivated it.
Five-point skill proposals may extend this schema with a base-state hash, skill
version, and expected diagnostic.

[`agent.py`](../src/autobcjfind/agent.py) implements the deterministic public
`RuleBasedAgent`.  The provider-neutral model request layer remains in
[`llm.py`](../src/autobcj_minireplay/llm.py).  Provider configuration and conversation
text are search provenance unless a released StageSpec explicitly declares them as
inputs.

### Skill

A skill is a versioned scientific transformation with four parts:

\[
\text{preconditions}
\longrightarrow \text{canonical transformation}
\longrightarrow \text{typed outputs}
\longrightarrow \text{exact checks}.
\]

Typical transformations add an obstruction-selected ansatz column, add an
ambiguity-selected cut row, replace a presentation by its quotient section, compile a
signed orbit, perform a rational lift, or invoke a downstream validator.  Skill
descriptions belong in [`skills/`](../skills/).  The public executable skill protocol
and its obstruction-column, kernel-row, and accept-affine implementations are in
[`skills.py`](../src/autobcjfind/skills.py).  Their numerical or symbolic work is
performed by checked-in Python or external exact backends.

### CompiledProblem

The public [`CompiledProblem`](../src/autobcjfind/research.py) contains exact \(A,b\),
the observable-equivalence matrix \(\mathcal S\), independent linear tests
\(\mathcal T x=t\), ordered row and column identifiers, and the originating
`stage_spec_hash`.  It repeats the coefficient-field identifier so the evaluator can
cross-check charter, stage, and compiler output; schema v1 implements exact arithmetic
over `Q`.  Its JSON contract is
[`compiled-problem.schema.json`](../schemas/compiled-problem.schema.json).  Production
compilers may carry additional coordinate maps and field metadata, but compiler output
remains immutable.

### DiagnosticState

Paper Sec. 4 and Appendix E define the production diagnostic target

\[
d(A,b;\mathcal S;\mathcal T)=\bigl(\operatorname{rank}A,
\operatorname{rank}[A\mid b],\ker A^T,\ker A,
\mathcal S(\ker A),\rho_{\rm used},\rho_{\rm new}\bigr),
\]

together with canonical pivot/free ordering, a particular solution, bad-point data,
and arithmetic-backend provenance.

The affine-demo `DiagnosticState` is deliberately smaller.  It stores the
iteration and matrix dimensions, `rank`, `augmented_rank`, the augmented RREF, pivot
columns, a particular solution or `null`, the ordered right kernel, and
`left_obstructions`.  `left_obstructions` contains only witnesses found for an
inconsistent system; each is normalized to \(y^Tb=1\).  It is not the complete
\(\ker A^T\) for a consistent system.

The public `ResearchDiagnosticState` in
[`research.py`](../src/autobcjfind/research.py) adds the complete ordered
left kernel, its target pairings \(L^Tb\), the used-equation residuals
\(Ax_{\rm p}-b\) and \(AK\), \(\mathcal S(K)\), held-out particular residual
\(\mathcal T x_{\rm p}-t\), held-out
kernel residuals \(\mathcal T K\), requested completion checks, and a fail-closed
quotient-aware decision.  A nonzero right kernel is accepted precisely when the
recorded affine witnesses, declared classification, and independent checks pass.  The
model also enforces rank--nullity and the canonical complete right kernel, so directions
cannot be omitted to manufacture uniqueness.  Its JSON contract is
[`research-diagnostic-state.schema.json`](../schemas/research-diagnostic-state.schema.json).
Bad-point, backend, and detailed arithmetic provenance remain domain-level extensions.

`ResearchDiagnosticState.from_mapping` validates serialization and internal
invariants; it does not turn an untrusted residual array into proof by itself.
`quotient_aware_accept` therefore takes the `ScientificCharter`, `ResearchStageSpec`,
and `CompiledProblem`, validates the stage against the charter, recomputes the record,
and compares canonical bytes before accepting.  A promoted
research-diagnostic envelope also validates its payload against this typed contract,
matches the payload and envelope stage hashes, and requires the payload problem hash as
an upstream dependency.

The affine diagnostic implementation is split between
[`exact.py`](../src/autobcjfind/exact.py) and [`models.py`](../src/autobcjfind/models.py).
The research evaluator composes it with \(\mathcal S\) and \(\mathcal T\) in
[`research.py`](../src/autobcjfind/research.py).
The compatible finite-field and five-point production layers add full left-kernel,
residual, bad-point, prime, backend, and profile records where their StageSpecs require
them.  Those implementations begin in
[`linear_algebra.py`](../src/autobcj_minireplay/linear_algebra.py) and
[`layered_full_numerator_solver.py`](../src/autobcj_minireplay/layered_full_numerator_solver.py).

### ArtifactEnvelope

At the paper level, a promoted output is described by `artifact_type`,
`schema_version`, `stage_spec_hash`, `skill_id`, ordered `upstream_hashes`, a typed
diagnostic or scientific payload, and `content_hash`.  That exact top-level contract is
implemented by `ResearchArtifactEnvelope` in
[`research.py`](../src/autobcjfind/research.py) and
[`research-artifact-envelope.schema.json`](../schemas/research-artifact-envelope.schema.json).
The affine-demo store in
[`artifacts.py`](../src/autobcjfind/artifacts.py) writes immutable
`kind/sha256.json` envelopes and connects StageSpec, diagnostic, proposal, and run
artifacts through sorted parent hashes.  The compatibility schema in
[`artifact_dag.py`](../src/autobcj_minireplay/artifact_dag.py) adds StageSpec hashes and
bundle-manifest verification for released scientific objects.  The complete schemas
and migration policy are in [ARTIFACTS.md](ARTIFACTS.md).

## State transition and feedback

One search step is

\[
S_{t+1}=\operatorname{Normalize}\!\left(F_\sigma(S_t,d_t)\right),
\qquad
d_t=\operatorname{Evaluate}\!\left(\operatorname{Compile}(S_t)\right).
\]

The evaluator determines the next branch.

| Exact result | Interpretation | Next transformation |
|---|---|---|
| `rank(A) < rank([A|b])` | The selected target is outside the current column image | Use a left-null witness \(\lambda^T A=0\), \(\lambda^T b\ne0\) to refine ansatz, routing, conventions, or target construction |
| Equal ranks with unresolved `ker(A)` | The equations are consistent but do not fix the declared quotient class | Use right-kernel support to add discriminating rows or declare and prove a quotient |
| Rank or pivot order changes across generic profiles | A bad point, convention mismatch, or insufficient sampling is present | Change the exact sampling profile and audit the affected map |
| Closure predicate holds | The affine family is fixed at the declared level | Freeze its hashes and run independent validation |

Left-null and right-kernel information is exact data.  It can be reused by later
proposals without retaining an interactive model transcript.

## Harness boundary

[`IterativeHarness`](../src/autobcjfind/harness.py) provides the public reference loop
for an already compiled affine StageSpec:

1. validate and normalize a StageSpec;
2. evaluate its exact rational diagnostic state;
3. select an applicable typed skill through the rule-based agent;
4. store StageSpec, diagnostic, and proposal artifacts;
5. apply the proposal to produce a new immutable StageSpec; and
6. accept the state when it is consistent and has no right-kernel freedom.

Step 6 is only the reference demo policy.  It must not be used to interpret the
five-point result, whose completed cut system has a 207-dimensional right kernel.  The
public `ResearchHarness` evaluates a hash-bound `(A,b;S;T)` object and accepts a
classified nonzero kernel when every requested exact check passes.  The five-point
harness adds the domain compiler, finite-field scheduling, rational reconstruction,
sealed validation, and replay stages around this state-machine pattern.
Parallel workers may change wall time while row order, pivot policy, canonical
representatives, and content hashes remain fixed.  Resource policies are recorded in
the production StageSpec execution view and in launch provenance.

## Reconstruction and validation boundaries

The reconstruction stage ends with an affine family

\[
x(D_s)=x^{(0)}+D_s x^{(1)}+K\alpha,
\]

where the released result has rank 920 and an ordered 207-dimensional right kernel.
The particular solution and kernel basis follow the canonical free-column convention
of paper Sec. 7.  Multi-prime solutions are lifted by CRT and bounded rational
reconstruction using
[`layered_qds_affine_lift.py`](../src/autobcj_minireplay/layered_qds_affine_lift.py).

Validation is a separate consumer of the frozen affine-family hashes.  It uses fresh
primes, seeds, and target evaluations and checks both the particular solution and every
kernel direction.  Stage--S then maps the 207 directions to the declared integration
quotient.  Amplitude validation maps a fixed representative through source integrals,
IBP reduction, and helicity or factorization comparisons.

This separation permits the numerator reconstruction, quotient theorem, and amplitude
checks to be evaluated independently when their inputs are available.  Version 0.1
does not bundle every production input needed for standalone full replay.

## Repository and release boundaries

The repository contains five distinct kinds of material.

- [`src/autobcjfind`](../src/autobcjfind/) contains the public exact-refinement core.
- [`src/autobcj_minireplay`](../src/autobcj_minireplay/) contains optimized exact
  primitives, five-point domain implementations, released replay code, and compatible
  research modules.
- [`specs/research`](../specs/research/) contains the checked-in scientific
  specifications used by those modules.
- [`ibp/`](../ibp/) contains Kira and FIRE inputs and backend-specific reduction
  material.
- [`release/`](../release/) contains compact certificates and affine-family data
  intended for readers.  Manuscript PDF and source files are not part of the GitHub
  release.

Large intermediate data are release inputs, not Python source.  The approximately
13 GB production archive is absent from v0.1, and no external DOI or checksum manifest
is recorded here.  Version 0.2 is planned to place that payload in an immutable
versioned DOI deposit and bind it to repository metadata with exact byte sizes and
SHA-256 checksums.  The planned format and publication gate are defined in
[ARTIFACTS.md](ARTIFACTS.md).

## Compatibility policy

The `autobcjfind` package is the public interface for new exact-refinement harness code.
The `autobcj_minireplay` import path remains valid for the released five-point code.
The two namespaces follow these rules:

1. Existing compatibility imports remain resolvable for the release series that cites
   them; a later move provides an explicit re-export or migration.
2. Artifact types, schema versions, canonical serialization, and hash semantics change
   only through explicit schema migration.
3. Research module names are implementation history and are not part of the stable
   interface unless listed in [RESEARCH_CODE.md](RESEARCH_CODE.md).
4. Replay resolves a recorded module or schema version; it never selects the newest
   file by directory order.
5. The compact Q-sector replay remains a golden compatibility example in
   [`examples/golden/q5`](../examples/golden/q5/).

The operational sequence is described in [WORKFLOW.md](WORKFLOW.md), and the detailed
paper-to-code index is in [PAPER_MAP.md](PAPER_MAP.md).
