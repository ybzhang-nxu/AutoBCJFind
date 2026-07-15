# Public core, compatibility code, and research modules

AutobcjFind contains a small reusable exact-computation core and a larger collection of
five-point reconstruction and validation modules.  New generic code uses the public
import path `autobcjfind`.  The historical `autobcj_minireplay` package remains the
compatible home of the five-point compiler, optimized production solvers, downstream
validators, and compact Q-sector replay.

This document classifies interfaces by role and stability.  It does not assign a
scientific status from a filename alone.  Scientific status comes from a normalized
specification, exact checks, promoted artifacts, and replay.

## Public-core boundary

The public core is [`src/autobcjfind`](../src/autobcjfind/).  It consists of
problem-independent exact-refinement semantics and a runnable reference harness.

| Module | Public responsibility | Current interface |
|---|---|---|
| [`canonical.py`](../src/autobcjfind/canonical.py) | Exact rational parsing, unique rational text, canonical JSON, and SHA-256 hashing | Public canonical-value schema version 1 |
| [`research.py`](../src/autobcjfind/research.py) | `ScientificCharter`, full generic `ResearchStageSpec`, hash-bound `CompiledProblem(A,b;S;T)`, coefficient-field cross-binding, complete left-kernel/\(L^Tb\) and used/quotient/test diagnostics, quotient-aware `ResearchHarness`, and paper-level artifact envelope | Public research-contract schemas version 1 |
| [`models.py`](../src/autobcjfind/models.py) | Frozen `StageSpec`, `Proposal`, and `DiagnosticState` models with validation and canonical mappings | Public affine StageSpec schema version 1 |
| [`exact.py`](../src/autobcjfind/exact.py) | Canonical rational RREF, affine particular solution, right kernel, and normalized left obstructions | Public exact evaluator |
| [`skills.py`](../src/autobcjfind/skills.py) | Typed obstruction-column, kernel-row, and affine-accept transformations | Public skill protocol and catalogue |
| [`agent.py`](../src/autobcjfind/agent.py) | Fixed-order rule-based selection over typed skills and exact diagnostics | Public deterministic agent |
| [`harness.py`](../src/autobcjfind/harness.py) | Iterative state transition and artifact lineage | Public `IterativeHarness` |
| [`artifacts.py`](../src/autobcjfind/artifacts.py) | Atomic immutable JSON store with sorted parent hashes and tamper checks | Public artifact schema version 1 |
| [`cli.py`](../src/autobcjfind/cli.py) | Runtime doctor, skill listing, built-in demos, and YAML StageSpec execution | Public command-line interface |

Public-core semantics are:

- exact inputs have explicit types and canonical order;
- rational inputs are integers or rational strings rather than floating-point values;
- scientific serialization is timestamp-free;
- content hashes bind scientific payloads and direct dependencies;
- rational RREF exposes canonical pivots, particular solutions, right kernels, and
  normalized left-obstruction witnesses;
- the research evaluator records \(L^Tb\), used-system residuals, `S(K)`, and
  independent particular/kernel `T` residuals, verifies the complete canonical kernel,
  and can accept a fully classified nonzero right kernel;
- skills apply typed row or column transformations to immutable states; and
- repeated runs produce identical scientific hashes and detect artifact tampering.

The examples
[`stagespec_left_obstruction.yaml`](../examples/stagespec_left_obstruction.yaml) and
[`stagespec_right_kernel.yaml`](../examples/stagespec_right_kernel.yaml), together with
[`test_public_harness.py`](../tests/test_public_harness.py), exercise both feedback
branches.  The core can support other multiplicities, ansätze, or inverse-construction
problems after a domain compiler has produced an exact affine StageSpec.

The paper-level example consists of
[`scientific_charter_quotient_demo.yaml`](../examples/scientific_charter_quotient_demo.yaml),
[`research_stagespec_quotient_demo.yaml`](../examples/research_stagespec_quotient_demo.yaml),
and [`compiled_problem_quotient_demo.yaml`](../examples/compiled_problem_quotient_demo.yaml).
[`test_research_contract.py`](../tests/test_research_contract.py) verifies hash binding,
quotient-aware acceptance, fail-closed \(S/T\) diagnostics, CLI execution, and artifact
payload typing and tamper detection.  Its acceptance checks validate the stage against
the charter and replay stored diagnostics against the compiled problem; structural
deserialization alone is not a scientific proof.

## Compatibility exact layer

The compatibility package also contains reusable exact components required by the
five-point computation described in the paper.

| Module | Responsibility |
|---|---|
| [`artifact_dag.py`](../src/autobcj_minireplay/artifact_dag.py) | StageSpec-bound scientific envelopes, closed bundle manifests, canonical JSON, and tamper checks |
| [`linear_algebra.py`](../src/autobcj_minireplay/linear_algebra.py) | Finite-field rank and affine solve with Python and python-flint backends |
| [`rational_reconstruction.py`](../src/autobcj_minireplay/rational_reconstruction.py) | CRT, bounded rational reconstruction, modular remapping, and rational-vector lift |
| [`spec.py`](../src/autobcj_minireplay/spec.py) | Compact Q-sector StageSpec loader and hash |
| [`cert.py`](../src/autobcj_minireplay/cert.py) | Compatibility certificate hashing and verification helpers |
| [`replay.py`](../src/autobcj_minireplay/replay.py) | Q-sector bundle construction and verification |
| [`api.py`](../src/autobcj_minireplay/api.py), [`cli.py`](../src/autobcj_minireplay/cli.py) | Compatibility transport for released workflows |

These modules retain their import paths because release artifacts and scripts record
them.  New generic harness integrations use `autobcjfind`; five-point replays use the
versions named by their specifications and manifests.

## Five-point domain implementation

The following modules implement the mathematical maps of v3 Secs. 5--8.

### Basis, quotient, and graph compiler

| Role | Modules |
|---|---|
| Raw contact ansatz, quotient, section, and signed orbits | [`full_basis_quotient.py`](../src/autobcj_minireplay/full_basis_quotient.py) |
| Independent basis audit | [`full_basis_independent_audit.py`](../src/autobcj_minireplay/full_basis_independent_audit.py) |
| Covariant coordinate and free-Lie descendant evaluation | [`full_basis_evaluator.py`](../src/autobcj_minireplay/full_basis_evaluator.py) |
| Graph, color, trace, symmetry, and Jacobi registry | [`graph_color_registry.py`](../src/autobcj_minireplay/graph_color_registry.py), [`graph_color_assembly.py`](../src/autobcj_minireplay/graph_color_assembly.py) |
| Cut-row and denominator compilation | [`full_basis_cut_lhs.py`](../src/autobcj_minireplay/full_basis_cut_lhs.py) |

### Reconstruction and exact validation

| Role | Modules |
|---|---|
| Layered row construction, affine solve, and profile audits | [`layered_full_numerator_solver.py`](../src/autobcj_minireplay/layered_full_numerator_solver.py) |
| Production scheduling and group replay | [`layered_full_numerator_production.py`](../src/autobcj_minireplay/layered_full_numerator_production.py) |
| Multi-prime \(D_s\)-affine rational lift | [`layered_qds_affine_lift.py`](../src/autobcj_minireplay/layered_qds_affine_lift.py) |
| Frozen-prime and frozen-seed independent validation | [`layered_sealed_validation.py`](../src/autobcj_minireplay/layered_sealed_validation.py) |
| Published-representative coordinate bridge | [`full_basis_affine_candidate_current_formula_coordinate_bridge.py`](../src/autobcj_minireplay/full_basis_affine_candidate_current_formula_coordinate_bridge.py) |

These modules currently combine domain mathematics, stage-specific schema validation,
artifact production, and resource scheduling.  Their promoted outputs are public
scientific data only when the corresponding promoted objects are actually checked in
or published through a bound external release.  Their internal helper functions remain
provisional unless they are listed as public core.

### Stage--S and amplitudes

| Role | Modules and inputs |
|---|---|
| Complete-kernel Stage--S proof | [`stage_s_generic_residual_theorem.py`](../src/autobcj_minireplay/stage_s_generic_residual_theorem.py) and related `stage_s_*` modules |
| Regular source-integral map | [`full_basis_regular_integrand_map.py`](../src/autobcj_minireplay/full_basis_regular_integrand_map.py), [`integrand_reduction_bridge.py`](../src/autobcj_minireplay/integrand_reduction_bridge.py) |
| Canonical integral basis | [`integral_basis.py`](../src/autobcj_minireplay/integral_basis.py), [`canonical_integral_basis.py`](../src/autobcj_minireplay/canonical_integral_basis.py) |
| Kira reduction | [`kira_explicit_reduction.py`](../src/autobcj_minireplay/kira_explicit_reduction.py), [`ibp/kira_5pt_explicit_reduction`](../ibp/kira_5pt_explicit_reduction/) |
| Independent FIRE reduction | [`fire_independent_reduction.py`](../src/autobcj_minireplay/fire_independent_reduction.py), [`ibp/fire_5pt_independent`](../ibp/fire_5pt_independent/) |
| Helicity and factorization inputs | [`helicity_kinematics.py`](../src/autobcj_minireplay/helicity_kinematics.py), [`factorization_kinematics.py`](../src/autobcj_minireplay/factorization_kinematics.py), target-specific modules |

Downstream validators consume a frozen representative or affine-family hash.  They do
not redefine the reconstructed family.

## Compatibility Q-sector

[`src/autobcj_minireplay/stage04i`](../src/autobcj_minireplay/stage04i/) and
[`replay.py`](../src/autobcj_minireplay/replay.py) implement the compact Q-sector case
study in paper Sec. 6.3.  They expose the 125-dimensional routed space, its even/odd
split, analytic box and triple visibility, finite-field reconstruction, and replay
certificates.

The golden bundle in [`examples/golden/q5`](../examples/golden/q5/) fixes compatibility
behavior.  Changes to the compact replay must continue to verify that bundle or provide
an explicit schema migration and a new golden version.

The Q-sector is an executable example of the same visibility and feedback principles.
The full numerator uses the 1,127-coordinate compiler and layered reconstruction
modules described above.

## Research modules

The package also contains modules for alternate targets, functional reconstruction,
branch-aware limits, additional source inventories, promotion records, performance
probes, and extended amplitude studies.  Many use descriptive prefixes such as
`phase3_*`, `phase4_*`, `gate*`, or a long scientific object name.

These modules are research entry points.  Their interfaces may follow a particular
StageSpec and artifact lineage rather than a general library API.  A research module
is citable when its exact result is represented by a promoted artifact and mapped to a
paper claim; its Python helper names remain provisional.

Research specifications are stored in
[`specs/research`](../specs/research/).  They bind conventions, source hashes, candidate
artifacts, backend inputs, and acceptance predicates for the corresponding stage.

## Agents, skills, and harness code

[`agent.py`](../src/autobcjfind/agent.py),
[`skills.py`](../src/autobcjfind/skills.py), and
[`harness.py`](../src/autobcjfind/harness.py) form the executable public reference
loop.  [`llm.py`](../src/autobcj_minireplay/llm.py) supplies a provider-neutral model
request layer.  [`agents/`](../agents/) is the home for additional role definitions,
and [`skills/`](../skills/) contains packaged scientific skills with their agent-facing
instructions.

An agent proposal has the following role:

1. identify the normalized state on which it acts;
2. select a registered skill;
3. provide a schema-valid change to scientific configuration;
4. cite the exact diagnostic that motivates the change; and
5. state a testable expected effect.

A skill defines preconditions, a deterministic transformation, typed outputs, and
exact checks.  Its executable mathematics calls checked-in compiler or evaluator code.
The harness validates, schedules, and records the transition.  Exact evaluators supply
ranks, solutions, kernels, and residuals.

Provider names, prompts, and transcripts may be retained as search provenance.  The
accepted scientific state is fixed by the normalized StageSpec, compiled inputs,
evaluator outputs, and artifact graph.

## Interface stability classes

| Class | Meaning | Examples |
|---|---|---|
| Stable scientific primitive | Problem-independent semantics with deterministic tests and versioned serialization | public rational StageSpec, exact RREF and diagnostics, canonical JSON and artifact hashes; compatibility finite-field solve, CRT and rational reconstruction |
| Stable artifact contract | Released schema or certificate format with a verifier | public artifact-store schema version 1; compatibility artifact-DAG schema version 1; released basis, validation, and affine-family objects |
| Domain public entry point | Reproducible scientific stage selected by a checked-in StageSpec | full-basis quotient, layered reconstruction, rational lift, sealed validation, Stage--S theorem |
| Provisional research API | Helper function or module organized around one investigation | target-specific and extended functional/reduction modules |
| External backend interface | Checked-in input generator and parser for an independently versioned tool | Kira, FIRE, FORM/TFORM, Fermat, FireFly integrations |

Only the first two classes promise source-level stability.  Domain entry points promise
replay of their released schemas and artifacts.  Provisional research APIs may be
refactored while preserving their promoted outputs and migration records.

## Promotion into the public core

A research component becomes a public-core component after it has:

1. a problem-independent input and output contract;
2. canonical ordering and serialization rules;
3. a versioned schema;
4. deterministic exact checks and negative or tamper tests;
5. no hidden dependency on a local path, mutable cache, or search transcript;
6. explicit resource and backend provenance where results may differ by backend;
7. a compact golden example;
8. documentation in [ARCHITECTURE.md](ARCHITECTURE.md) and
   [PAPER_MAP.md](PAPER_MAP.md); and
9. compatibility re-exports for released `autobcj_minireplay` imports.

The public extraction now provides both levels: the small affine StageSpec with three
deterministic refinement skills, and the complete generic charter/research-stage/
`(A,b;S;T)` contract with quotient-aware acceptance and explicit provenance.  The next
extraction boundary is a five-point domain-compiler adapter that emits the public
`CompiledProblem` contract, followed by modular-evaluator and closed-bundle interfaces
that preserve the existing compatibility schemas.

## Dependency direction

The intended dependency direction is:

```text
five-point compiler ----> normalized affine state ----> exact evaluator
                              ^                           |
                              |                           v
agent / provider ----> typed proposal <---- skills <--- diagnostic
                              |
                              v
                            harness ----> artifact stores ----> replay
```

The public core imports no model provider, five-point graph registry, Kira/FIRE
adapter, or target-specific amplitude module.  Domain code may use core serialization,
arithmetic, state, and artifact primitives.  Transport code may invoke domain entry
points while their mathematical outputs remain evaluator-defined.

## External tools

The paper records Python 3.12, python-flint, SymPy, FORM/TFORM, Kira, FIRE, FireFly,
Fermat, and scalar-integral backends.  Exact versions, invocation arguments, and binary
hashes belong in the toolchain or stage artifact.  Backend-specific inputs are checked
in when they are compact, as in [`ibp/`](../ibp/).

An external program output is accepted after parsing into a typed canonical form and
checking the identities declared by the StageSpec.  Independent backends retain their
own provenance and are compared only after conversion to the same declared basis and
prescription.

## Research data and source code

Large row stores, expanded maps, proof ledgers, and reduction caches are data products.
They are absent from v0.1 and planned for the v0.2 versioned DOI deposit described in
[ARTIFACTS.md](ARTIFACTS.md).  Python source, compact specifications, selected compact
certificates, and replay scripts remain in the repository.

Source code refers to an external data object by logical role, version DOI, exact byte
size, and SHA-256 digest.  Local mount points and cache directories are execution
configuration.

## Changes and review

A change to research code should state which of the following it affects:

- normalized scientific inputs;
- coordinate or row ordering;
- exact arithmetic semantics;
- artifact schema or hash content;
- resource scheduling only;
- external backend translation; or
- documentation only.

Changes to the first four require new scientific hashes and replay.  Scheduling-only
changes retain the same science hash and receive new execution provenance.  Changes to
a released schema retain the old verifier and define an explicit migration.

The full operational sequence is in [WORKFLOW.md](WORKFLOW.md).  Formula-level
traceability is in [PAPER_MAP.md](PAPER_MAP.md).
