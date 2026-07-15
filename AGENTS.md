# Instructions for agents

These instructions apply to the entire AutobcjFind repository.  They cover coding
agents, research agents, scripted harnesses, and model-assisted workflows.

## Project objective

AutobcjFind develops exact, replayable inverse-construction methods for scattering
amplitudes.  The current scientific application is the local one-loop five-gluon BCJ
numerator problem described in *Constructing the Inverse Problem: Adaptive Exact
Reconstruction of One-Loop Five-Gluon BCJ Numerators* by Lin Mai and Yaobo Zhang.
That manuscript is prepared for separate arXiv distribution; its PDF and LaTeX source
are not repository artifacts.

Every scientific change must preserve a direct path from normalized inputs to exact
diagnostics, promoted artifacts, and replay checks.

## Read before changing code

Use these documents as the repository map:

1. [`README.md`](README.md) for scope, current claims, demo, and release limitations;
2. [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for component and schema boundaries;
3. [`docs/WORKFLOW.md`](docs/WORKFLOW.md) for the computational sequence;
4. [`docs/PAPER_MAP.md`](docs/PAPER_MAP.md) for formula-to-code traceability;
5. [`docs/ARTIFACTS.md`](docs/ARTIFACTS.md) for artifact and external-data rules; and
6. [`docs/RESEARCH_CODE.md`](docs/RESEARCH_CODE.md) for interface stability.

Read the StageSpec and every directly referenced input before running or editing a
stage.  Resolve repository paths relative to the repository root.

## Code layers

### Public core

[`src/autobcjfind`](src/autobcjfind/) is the problem-independent public reference
layer.  It contains canonical rational values, frozen data models, exact rational RREF,
typed skills, a deterministic agent, an iterative harness, immutable artifacts, and a
CLI.

Keep this layer independent of five-point graph registries, amplitude targets, model
providers, and external symbolic-reduction programs.

### Compatible five-point layer

[`src/autobcj_minireplay`](src/autobcj_minireplay/) contains the released five-point
compiler and research implementation.  It includes optimized finite-field arithmetic,
CRT and rational reconstruction, basis and graph compilers, layered production,
sealed validation, Stage--S proofs, amplitude checks, and Q-sector replay.

Preserve recorded import paths, artifact types, schema versions, coordinate ordering,
and hash semantics.  A migration must keep the old verifier or provide an explicit
versioned conversion.

### Research code

Long, stage-specific modules and files selected by
[`specs/research`](specs/research/) are research entry points.  Their helper functions
are provisional unless [`docs/RESEARCH_CODE.md`](docs/RESEARCH_CODE.md) lists them as a
stable interface.  Their promoted artifacts remain scientific records.

## Trust boundary

The v3 workflow keeps a scientific charter fixed while typed proposals revise a finite
stage specification.  The public `research.py` contract implements the generic charter,
full research-stage fields, compiled `(A,b;S;T)` object, and quotient-aware acceptance.
The older affine harness remains a reference implementation of the post-compilation
`A x = b` refinement loop; neither public path is the optimized five-point compiler.
The workflow assigns distinct responsibilities.

- A charter and StageSpec author declares the objective, admissible representation
  class, equivalence relation, conventions, exact inputs, allowed transformations, and
  completion predicates.
- An agent proposes a typed structural change.
- A skill turns the proposal into a deterministic transformation with exact checks.
- A harness normalizes states, invokes components, schedules work, and records lineage.
- An exact evaluator computes ranks, pivots, solutions, obstructions, kernels,
  reconstructions, and residuals supported by that stage.
- Artifact and replay code binds the result to schemas, canonical serialization,
  parents, upstream hashes, and independent validation.

Accept scientific values from exact evaluators and verified artifacts.  Treat model
text, heuristic scores, floating-point probes, process exits, and logs as proposal or
diagnostic context.

## Exact constraint workflow

For a compiled affine problem \(Ax=b\):

1. normalize variable, equation, row, and column order;
2. compute `rank(A)` and `rank([A|b])` exactly;
3. if the system is inconsistent, use a witness \(y^TA=0\), \(y^Tb\ne0\) to select
   admissible columns, routing audits, or target audits;
4. if the system is consistent with a right kernel, use candidate-row action on that
   kernel or evaluate the observable-equivalence map declared by the charter;
5. create a new immutable StageSpec for each accepted transformation;
6. freeze the candidate before independent validation; and
7. record both successful and failed exact branches by content hash when they are
   scientifically useful.

The public examples are
[`examples/stagespec_left_obstruction.yaml`](examples/stagespec_left_obstruction.yaml)
and [`examples/stagespec_right_kernel.yaml`](examples/stagespec_right_kernel.yaml).
The quotient-aware contract example is the charter/stage/problem triple beginning at
[`examples/scientific_charter_quotient_demo.yaml`](examples/scientific_charter_quotient_demo.yaml).
The full five-point compiler constructs \(A_C=R_CPJB\) as mapped in
[`docs/PAPER_MAP.md`](docs/PAPER_MAP.md).

## StageSpecs and schemas

- The public affine `StageSpec` schema is implemented in
  [`src/autobcjfind/models.py`](src/autobcjfind/models.py).
- The generic paper-level `ScientificCharter`, `ResearchStageSpec`,
  `CompiledProblem(A,b;S;T)`, `ResearchDiagnosticState`, and provenance envelope are
  implemented in [`src/autobcjfind/research.py`](src/autobcjfind/research.py), with
  strict version-1 schemas under [`schemas`](schemas/).
- Full five-point StageSpecs are stage-specific YAML files under
  [`specs/research`](specs/research/) with validators in their producing modules.
- Do not present the affine-demo `StageSpec` as the full research contract, and do not
  present the generic `ResearchStageSpec` as a replacement for five-point domain
  compilation or its absent production inputs.
- Scientific coordinate order, signs, routing, primes, seeds, targets, versions, and
  acceptance predicates are hashed inputs.
- Worker counts, CPU placement, temporary paths, and caches are execution data.  Keep
  them separate from the scientific view when a stage supports that distinction.
- Never add a schema field that can affect a claim without including it in the
  scientific hash.

## Artifacts

Use the public immutable store in
[`src/autobcjfind/artifacts.py`](src/autobcjfind/artifacts.py) for generic harness
objects.  Use
[`src/autobcj_minireplay/artifact_dag.py`](src/autobcj_minireplay/artifact_dag.py) and
stage-specific certificate builders for compatible five-point release objects.

Artifact rules:

- use canonical JSON and lowercase SHA-256 identities;
- keep parent or upstream hashes sorted and explicit;
- put claim-relevant data in the hashed payload;
- put timestamps, wall time, hostnames, and local paths only in non-scientific metadata;
- write immutable objects rather than replacing an earlier scientific result;
- verify dependency closure before promotion;
- replay promoted roots in a fresh process; and
- change schema versions explicitly.

Do not edit released certificate payloads by hand to make a verifier pass.  Rebuild the
object from its fixed inputs and record a new content hash.

## Agents and skills

Provider-neutral role profiles are under [`agents`](agents/), and their public typed
interfaces are defined in [`schemas`](schemas/).  Packaged skills are under
[`skills`](skills/).  A scientific skill defines:

```text
preconditions -> canonical transformation -> typed output -> exact checks
```

Agents select among admissible skills or construct schema-valid proposals.  They do
not supply accepted ranks, coefficients, residuals, or closure claims.  Provider
configuration and transcripts are search provenance unless a StageSpec explicitly
declares them as scientific inputs.

When adding a skill:

1. state its trigger and mathematical effect;
2. identify the code it invokes;
3. define input and output types;
4. add exact positive and negative tests;
5. record its paper section or formula where applicable; and
6. keep the skill description short enough to audit.

## Code changes

- Use exact integers, rational strings, `Fraction`, or declared finite fields for
  scientific arithmetic.  Floating-point values may be used for performance probes,
  never for an exact acceptance predicate.
- Preserve deterministic ordering and canonical representatives.
- Keep generic interfaces in `src/autobcjfind` and five-point physics in the compatible
  domain layer.
- Keep external executables behind typed input and output adapters.
- Avoid hidden reads from the newest file, mutable cache, user home directory, or
  machine-local installation.
- Add a paper-map entry when code implements or changes a manuscript equation or claim.
- Add an artifact migration when serialized scientific content changes.
- Keep unrelated user and agent changes intact.
- Do not interrupt, delete, replace, or repurpose a running computation unless the task
  explicitly places that computation in scope.

## Tests and checks

For public-core changes, run:

```bash
PYTHONPATH=src python3 -m pytest -q tests/test_public_harness.py
```

For release-policy changes, run:

```bash
python3 -m pytest -q tests/test_release_hygiene.py
python3 scripts/release_preflight.py --root .
```

Run the smallest relevant domain verifier for a compatible five-point change.  A large
production run is not a substitute for unit, property, tamper, and compact replay
tests.

Report commands, versions, and outcomes.  If an optional dependency is unavailable,
state which checks were not run and continue with applicable exact checks.

## Repository and data hygiene

Follow [`.gitignore`](.gitignore), [`SECURITY.md`](SECURITY.md), and
[`THIRD_PARTY.md`](THIRD_PARTY.md).

- Do not commit credentials, private keys, provider tokens, local environment files,
  absolute user paths, scratch mounts, logs, caches, virtual environments, copied
  package metadata, or vendor binaries.
- Keep individual repository files below the release preflight size limit.
- Keep archives and the approximately 13 GB production payload outside Git.
- The payload is deferred to v0.2.  Before that archival release, bind external data to
  an immutable version DOI, byte sizes, archive SHA-256 values, and per-file checksums as specified in
  [`docs/ARTIFACTS.md`](docs/ARTIFACTS.md).
- Do not describe the external archive as published until its DOI and checksum manifest
  exist in the release metadata.

## Scientific writing

Write directly and distinguish these categories:

- exact theorem or identity;
- result verified by checked-in compact evidence;
- result requiring an external production artifact;
- diagnostic or performance measurement; and
- proposed extension.

Use the paper's notation and equation labels.  State the basis, quotient, prescription,
and kinematic assumptions near each claim.  Do not expand a compact certificate into a
broader claim than its StageSpec and verifier support.

## Contribution, conduct, and license

Follow [`CONTRIBUTING.md`](CONTRIBUTING.md) and
[`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).  The current repository is all rights
reserved under [`LICENSE`](LICENSE).  A public open-source license will be selected by
the copyright holders before an open-source release.
