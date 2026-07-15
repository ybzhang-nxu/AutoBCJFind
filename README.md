# AutobcjFind v0.1

AutobcjFind is the compact software and evidence companion to
*Constructing the Inverse Problem: Adaptive Exact Reconstruction of One-Loop
Five-Gluon BCJ Numerators* by Lin Mai and Yaobo Zhang.  It combines a structured
ansatz, quotient and symmetry maps, cut constraints, exact rank diagnostics, rational
reconstruction, observable-equivalence classification, and downstream amplitude
checks.

The repository has two executable levels:

- [`src/autobcjfind`](src/autobcjfind/) is a small public reference harness for typed
  exact constraint feedback.
- [`src/autobcj_minireplay`](src/autobcj_minireplay/) contains the compatible
  five-point compiler, optimized finite-field reconstruction, proof stages, amplitude
  validators, and compact replay code used by the paper draft.

The accompanying manuscript is the 15 July 2026 v3 draft.  Its PDF and LaTeX source
are maintained separately for arXiv submission; they are not part of this
GitHub repository or its release archive.  The formula-level index in
[`docs/PAPER_MAP.md`](docs/PAPER_MAP.md) follows the manuscript's v3 section and
appendix order without depending on a bundled copy.

## Release boundary

Version 0.1 is a compact GitHub snapshot.  It contains the public reference harness,
five-point research source and specifications, the sparse rational affine family, and
selected exact certificates.  It supports the public affine-system
demos, repository integrity checks, inspection of the released vectors and
certificates, and the compact Q-sector compatibility replay.

Version 0.1 does **not** claim a standalone regeneration or full replay of the complete
five-point production calculation.  Expanded maps, production row stores, full proof
ledgers, reduction caches, and some upstream records referenced by the scientific
certificates are outside this Git tree.  The approximately 13 GB production payload is
planned for a v0.2 archival data release with a version DOI, exact byte sizes, and
archive and per-file SHA-256 manifests.  Until that deposit exists, references to the
full release layout in the manuscript describe the target archival package rather than
files all bundled in v0.1.

## Results represented in this repository

The paper draft and compact release describe the following exact construction.

| Object | Reported exact result | Repository entry |
|---|---|---|
| Contact-graded presentation | 17,824 raw columns | [`full_basis_quotient.py`](src/autobcj_minireplay/full_basis_quotient.py) |
| Standard quotient | 10,724 basis columns and a 7,100-dimensional presentation kernel | [`release/certificates/basis`](release/certificates/basis/) |
| Signed dihedral orbit space | 1,127 master coordinates | [`layered_full_numerator_solver.py`](src/autobcj_minireplay/layered_full_numerator_solver.py) |
| Layered cut system | cumulative ranks 547, 812, 916, and 920 | [`layered_full_numerator_production.py`](src/autobcj_minireplay/layered_full_numerator_production.py) |
| Affine numerator family | rank 920 and nullity \(1127-920=207\) | [`release/certificates/reconstruction`](release/certificates/reconstruction/) |
| Rational lift | \(x(D_s)=x^{(0)}+D_sx^{(1)}+K\alpha\) with an ordered 207-column kernel | [`release/affine-family/qds-affine-cas`](release/affine-family/qds-affine-cas/) |
| Independent cut validation | exact residual checks for the particular solution and every kernel direction | [`release/certificates/validation`](release/certificates/validation/) |
| Stage--S classification | all 207 ordered kernel directions vanish in the declared Stage--S quotient | [`release/certificates/stage-s`](release/certificates/stage-s/) |
| Representative bridge | exact membership of the comparison representative in the affine family | [`release/certificates/representative`](release/certificates/representative/) |
| Downstream checks | canonical integral-basis and selected amplitude-validation certificates | [`release/certificates/integrals`](release/certificates/integrals/), [`release/certificates/amplitudes`](release/certificates/amplitudes/) |

The 207 directions are the right kernel of the closed cut system in the chosen 1,127
orbit-master coordinates.  They are an affine ambiguity before the stated Stage--S
quotient, rather than 207 unrelated numerator constructions.

## Scope and current limitations

This is the compact v0.1 research snapshot associated with the separately maintained
v3 manuscript.

- The two refinement demos below use small rational affine systems after compilation to
  `A x = b`.  A separate quotient-aware example exercises the paper-level charter,
  `ResearchStageSpec`, and compiled `(A,b;S;T)` contract.  Neither example reproduces
  the five-point production calculation.
- The five-point result is defined by the conventions, StageSpecs, code revisions, and
  exact certificates mapped in [`docs/PAPER_MAP.md`](docs/PAPER_MAP.md).
- The checked-in [`release/`](release/) is a compact evidence package.  It contains
  selected certificates and sparse affine-family objects, but neither the manuscript nor every
  production row store, expanded map, proof ledger, reduction cache, or upstream root
  listed in the manuscript's evidence index.
- The approximately 13 GB production payload is not present in v0.1.  Its planned v0.2
  deposit requires an immutable external version DOI, exact byte sizes, archive and
  per-file SHA-256 checksums, and a repository manifest.  Those identifiers do not yet
  exist in this snapshot.
- Full regeneration that requires the absent large objects is therefore not yet a
  standalone public replay from this repository.  The limited v0.1 checks listed in
  the release boundary remain available from the checked-in release material.
- External Kira, FIRE, FORM/TFORM, Fermat, FireFly, Singular, and related tools retain
  their own installation and license requirements.  This repository includes compact
  human-readable inputs where appropriate, not third-party executables.

The exact claim boundary, ancillary-data plan, and replay checks are described in
[`docs/ARTIFACTS.md`](docs/ARTIFACTS.md) and
[`docs/WORKFLOW.md`](docs/WORKFLOW.md).

## Five-minute public demo

The reference harness requires Python and PyYAML.  Python 3.12 matches the recorded
paper environment.  From the repository root:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install PyYAML
export PYTHONPATH="$PWD/src"
export PYTHONDONTWRITEBYTECODE=1
DEMO_ARTIFACTS="$(mktemp -d)"
.venv/bin/python -m autobcjfind doctor
.venv/bin/python -m autobcjfind list-skills
.venv/bin/python -m autobcjfind demo all --artifacts "$DEMO_ARTIFACTS"
```

The two demonstrations exercise both exact feedback branches:

1. an inconsistent system returns a normalized left obstruction; the
   `obstruction-column` skill adds a column that couples to it;
2. a consistent underdetermined system returns a right kernel; the `kernel-row` skill
   adds a row that resolves it; and
3. the `accept-affine` skill accepts the resulting consistent full-rank system.

The output reports `accepted` for both examples.  The action sequences are
`add_column, accept` and `add_row, accept`.  Artifacts are canonical JSON objects whose
SHA-256 identities are stable across repeated runs.  The source StageSpecs are
[`examples/stagespec_left_obstruction.yaml`](examples/stagespec_left_obstruction.yaml)
and [`examples/stagespec_right_kernel.yaml`](examples/stagespec_right_kernel.yaml).

To run one case directly:

```bash
.venv/bin/python -m autobcjfind run \
  examples/stagespec_left_obstruction.yaml \
  --artifacts "$DEMO_ARTIFACTS/left-obstruction"
```

The public CLI is implemented in [`src/autobcjfind/cli.py`](src/autobcjfind/cli.py).

The paper-level contract also has a small executable case whose right kernel remains
one-dimensional but is accepted because both `S(K)` and the independent `T` residuals
vanish:

```bash
.venv/bin/python -m autobcjfind evaluate-research \
  examples/scientific_charter_quotient_demo.yaml \
  examples/research_stagespec_quotient_demo.yaml \
  examples/compiled_problem_quotient_demo.yaml \
  --artifacts "$DEMO_ARTIFACTS/research"
```

This path uses [`research.py`](src/autobcjfind/research.py) and writes the explicit
paper-level provenance envelope containing `stage_spec_hash`, `skill_id`,
`upstream_hashes`, and the full diagnostic payload.  It is a generic exact-rational
contract example, not a substitute for the deferred five-point production stores.

The compact five-point Q-sector bundle can be checked without regenerating the large
production stores:

```bash
PYTHONPATH=src .venv/bin/python -m autobcj_minireplay.cli \
  verify examples/golden/q5/reports/replay_summary.json
```

This verifier recomputes the StageSpec binding, artifact dependency DAG, finite-field
rank and solve, coefficient expansion, and sealed holdout checks.  The complete
five-point StageSpecs are under [`specs`](specs/); the paper-facing subset is mirrored
under [`specs/research`](specs/research/).  Matching runner programs are under
[`scripts`](scripts/).  Production runners that consume the absent large stores remain
blocked until those stores are restored with their published checksums.

## How the method is divided

AutobcjFind follows the v3 distinction between a fixed scientific charter and a mutable
stage specification.  The public [`research.py`](src/autobcjfind/research.py) contract
implements `ScientificCharter`, the complete generic `ResearchStageSpec` field set, a
hash-bound `CompiledProblem(A,b;S;T)`, the complete left kernel and \(L^Tb\), exact
used-equation residuals, `S(K)` and `T`-residual diagnostics, and quotient-aware
acceptance.  The charter, stage, and compiled problem cross-bind the exact coefficient
field; the v1 reference evaluator accepts only `Q`.  The older
`StageSpec`/`IterativeHarness` remains as a small post-compilation refinement demo.  The
five-point compatibility layer carries the domain-specific compiler and optimized
production evaluators.

The v0.1 `ResearchHarness` starts from an already compiled, hash-bound
`CompiledProblem`; it verifies that object against the charter/stage declarations and
evaluates it exactly, but does not independently regenerate the domain compiler output.
Regeneration from the complete five-point primitive inputs belongs to the v0.2
production replay boundary.

The implementation uses the following trust boundary.

| Component | Role |
|---|---|
| Scientist or charter/StageSpec author | Declares the physical objective, admissible representation class, equivalence relation, conventions, transformations, and completion tests |
| Agent | Selects or proposes a typed structural change from the current exact diagnostic |
| Skill | Implements a versioned transformation with preconditions, typed output, and exact checks |
| Harness | Normalizes states, invokes evaluators and skills, schedules work, and records lineage |
| Exact evaluator | Computes ranks, pivots, particular solutions, left obstructions, right kernels, rational lifts, and exact residuals at the capability level of the selected stage |
| Artifact and replay layer | Binds scientific inputs and outputs by canonical serialization, parent hashes, schemas, and independent checks |

Agents generate proposals.  Exact evaluators determine consistency and ambiguity;
quotient and validation evaluators determine scientific closure.  The legacy refinement
demo accepts only a consistent full-rank affine system; the public `ResearchHarness`
also demonstrates acceptance with a classified nonzero kernel.  The five-point result
is closed with a 207-dimensional cut kernel because every ordered direction is
annihilated by the declared observable map and the independent checks pass.  Model
prose, floating-point agreement, and process exit status are not exact certificates.
Loading a diagnostic checks its structure and internal invariants.  The public
`quotient_aware_accept` verifier additionally requires the declared stage and compiled
problem, verifies the stage against the scientific charter, and recomputes the
diagnostic before returning a decision.

For a cut family \(C\), the five-point compiler constructs

\[
A_C=R_C PJB,\qquad A_Cx=b_C,
\]

where \(B\) is the ansatz embedding, \(J\) is the free-Lie descendant compiler, \(P\)
applies quotient and orbit maps, and \(R_C\) evaluates the selected cut rows.  Exact
left-null and right-kernel data drive the next ansatz or constraint refinement.  The
full architecture is documented in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Repository layout

| Path | Contents |
|---|---|
| [`src/autobcjfind`](src/autobcjfind/) | Public charter/research contracts, exact affine models, evaluators, skills, harnesses, artifact stores, and CLI |
| [`src/autobcj_minireplay`](src/autobcj_minireplay/) | Compatible five-point compiler, production solvers, replay modules, Stage--S proof code, and amplitude validators |
| [`examples`](examples/) | Affine-refinement and quotient-aware research-contract examples, plus the compact Q-sector golden bundle |
| [`skills`](skills/) | Packaged scientific skills and the end-to-end exact-search skill |
| [`agents`](agents/) | Provider-neutral coordinator, ansatz, constraint, verifier, and physics-critic profiles |
| [`schemas`](schemas/) | Affine-demo and research-level Charter, StageSpec, `(A,b;S;T)`, diagnostic, proposal, and artifact JSON Schemas |
| [`specs`](specs/) | Complete five-point StageSpecs; `specs/research` is the paper-facing subset |
| [`config`](config/) | Portable exact-toolchain declarations and a local-performance template |
| [`release`](release/) | Compact certificates and sparse rational affine-family objects; no manuscript files |
| [`ibp`](ibp/) | Human-readable Kira and FIRE problem definitions and inputs |
| [`docs`](docs/) | Architecture, workflow, paper mapping, artifact policy, and research-code boundaries |
| [`tests`](tests/) | Public harness and release-hygiene tests |
| [`scripts`](scripts/) | Release preflight and repository utilities |
| [`.github/workflows`](.github/workflows/) | Continuous-integration configuration |

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) defines the public core, compatible
  five-point layer, data contracts, state machine, and replay boundary.
- [`docs/WORKFLOW.md`](docs/WORKFLOW.md) follows the computation from StageSpec through
  exact feedback, rational lift, validation, Stage--S, amplitudes, and release.
- [`docs/PAPER_MAP.md`](docs/PAPER_MAP.md) maps manuscript v3 Secs. 1--9 and Apps. A--G to code,
  specifications, compact artifacts, and explicitly deferred evidence.
- [`docs/ARTIFACTS.md`](docs/ARTIFACTS.md) defines artifact schemas, compact release
  contents, and the planned DOI-plus-checksum protocol for the missing large data.
- [`docs/RESEARCH_CODE.md`](docs/RESEARCH_CODE.md) separates stable public interfaces,
  compatibility code, domain entry points, and provisional research modules.
- [`AGENTS.md`](AGENTS.md) gives repository-wide instructions for coding and research
  agents.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) describes issue, code, test, data, and pull-request
  expectations.

## Verification

Install the declared test dependencies and run the public tests:

```bash
.venv/bin/python -m pip install -e ".[test]"
PYTHONPATH=src .venv/bin/python -m pytest -q \
  tests/test_public_harness.py tests/test_research_contract.py \
  tests/test_release_hygiene.py
```

Run the release-policy scanner separately:

```bash
python3 scripts/release_preflight.py --root .
```

The preflight is fail-closed.  It checks the repository layout, large or undeclared
files, archives, generated caches, machine-local paths, possible credentials, and
vendor binaries.  A failed preflight identifies release work that remains; it does not
alter scientific artifacts.

For a host-specific worker and CPU-affinity profile, run:

```bash
python3 scripts/configure_local_performance.py --root .
```

This writes the gitignored `config/local_performance.json`.  The generated file affects
scheduling only and is excluded from release archives; it is not a mathematical
StageSpec input.

To create and verify the deterministic GitHub upload archive outside the source tree:

```bash
python3 scripts/build_release_archive.py \
  --root . --output ../AutobcjFind-github.tar.gz
python3 scripts/verify_release_manifest.py \
  --archive ../AutobcjFind-github.tar.gz --expected-prefix AutobcjFind
sha256sum ../AutobcjFind-github.tar.gz
```

The archive embeds a sorted `MANIFEST.sha256`, normalizes tar metadata, excludes local
performance settings, and is self-verified before the output path is atomically
replaced.

## Planned v0.2 production data

The absent approximately 13 GB production payload is deferred to v0.2.  It will
be divided by scientific role, deposited in an immutable DOI-bearing data repository,
and bound to the source release by a machine-readable manifest.  The manifest must
record:

- a concept DOI and an immutable version DOI;
- the source revision and, when available, the separately published arXiv identifier;
- each archive's logical role, exact byte size, media type, and SHA-256 digest; and
- a per-file content-manifest checksum.

Readers must verify archive checksums before extraction and per-file checksums after
extraction.  Mirrors are equivalent only when the downloaded bytes have the same
SHA-256 digest.  The detailed proposed partition and manifest schema are in
[`docs/ARTIFACTS.md`](docs/ARTIFACTS.md).

## Citation

Citation metadata for AutobcjFind v0.1 and authors Lin Mai and Yaobo Zhang are provided
in [`CITATION.cff`](CITATION.cff).  The source repository is
[`ybzhang-nxu/AutoBCJFind`](https://github.com/ybzhang-nxu/AutoBCJFind); DOI fields
remain absent until archival identifiers exist.

When using the five-point scientific result, cite the associated paper after its arXiv
identifier is public, as well as the software and data release identified by its final
version DOI.
The repository intentionally does not distribute the manuscript PDF, LaTeX source, or
bibliography.

## License

The current repository is all rights reserved under [`LICENSE`](LICENSE).  It is made
available for inspection and review; no open-source license is granted by this
snapshot.  Third-party programs, publications, formulas, and data retain their own
terms as summarized in [`THIRD_PARTY.md`](THIRD_PARTY.md).

Before a public open-source release, the copyright holders will select an appropriate
license, replace the current notice, and update the citation, contribution, and
third-party metadata to match it.

Security reporting is described in [`SECURITY.md`](SECURITY.md), and project conduct is
covered by [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

## Uploading this snapshot to GitHub

Verify and extract the generated package, then create the repository history with the
author identity you want recorded:

```bash
sha256sum -c AutobcjFind-github.tar.gz.sha256
tar -xzf AutobcjFind-github.tar.gz
cd AutobcjFind
git init -b main
git add .
git commit -m "Initial AutobcjFind research release"
git remote add origin git@github.com:ybzhang-nxu/AutoBCJFind.git
git push -u origin main
```

Before making the repository public, verify the `CITATION.cff` author metadata and add
the arXiv identifier after the manuscript is posted.  If the intended release is open
source, replace the current
all-rights-reserved `LICENSE` with the license chosen by all copyright holders.  Add
the v0.2 production-data DOI and checksums only after the external archive has actually
been deposited.
