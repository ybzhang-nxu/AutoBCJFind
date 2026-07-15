# Contributing to AutobcjFind

AutobcjFind welcomes precise bug reports, reproducibility reports, documentation
improvements, tests, and proposed scientific or engineering changes.  The project is a
research snapshot, so every contribution should identify the mathematical object,
code layer, and evidence it affects.

Read [`README.md`](README.md), [`AGENTS.md`](AGENTS.md), and
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) before making a substantial change.

## Current license status

The repository is currently all rights reserved under [`LICENSE`](LICENSE).  It is not
an open-source release.  The copyright holders intend to select and publish an
open-source license before a public open-source release.

Before submitting substantial code or data, contact the maintainers to confirm the
applicable contribution and licensing terms.  A submission must be your own work or
material you are authorized to submit.  Public review of a proposal does not change
the license of repository material or third-party dependencies.

## Ways to contribute

Useful contributions include:

- a minimal reproducible bug report;
- an exact counterexample or missing validation case;
- clearer documentation or formula-to-code mapping;
- unit, property, tamper, or replay tests;
- a problem-independent improvement to the public core;
- a five-point compiler or validator correction with exact evidence;
- a new typed skill with deterministic checks;
- a schema migration with backward verification;
- release-hygiene or security improvements; and
- metadata for a versioned external research-data deposit.

Use a GitHub issue or discussion for a change that affects a public interface, artifact
schema, paper claim, large data object, external backend, or several modules.  State
the proposed scope before starting an expensive computation.

Security reports follow [`SECURITY.md`](SECURITY.md), not a public issue.

## Development setup

The public reference harness requires Python and PyYAML.  Python 3.12 matches the
paper's recorded environment.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[test]"
export PYTHONPATH="$PWD/src"
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -m autobcjfind doctor
.venv/bin/python -m autobcjfind demo all --artifacts "$(mktemp -d)"
```

The full five-point layer has additional optional dependencies, including
python-flint, SymPy, FORM/TFORM, Kira, FIRE, FireFly, Fermat, Singular, and related
algebra packages.  Install them independently and follow their upstream licenses.  Do
not copy their binaries or environments into this repository.

## Choose the correct layer

### Public core

Change [`src/autobcjfind`](src/autobcjfind/) for problem-independent exact-state,
diagnostic, skill, harness, artifact, or CLI behavior.  Public-core changes require:

- a typed and documented interface;
- exact deterministic behavior;
- canonical ordering and serialization;
- tests for left-obstructed, right-underdetermined, and accepted states where relevant;
- tamper or malformed-input tests for artifact and schema changes; and
- no dependency on five-point physics or a model provider.

### Compatible five-point layer

Change [`src/autobcj_minireplay`](src/autobcj_minireplay/) for the five-point ansatz,
graph and cut compilers, optimized arithmetic, rational lift, Stage--S proof, amplitude
validation, or compact replay.  These changes require:

- the controlling StageSpec under [`specs/research`](specs/research/);
- preserved basis, graph, row, pivot, and free-column order unless the change explicitly
  versions them;
- exact comparison with the previous artifact or a stated migration;
- the smallest relevant independent validation; and
- an update to [`docs/PAPER_MAP.md`](docs/PAPER_MAP.md) when a paper formula or claim is
  affected.

### Skills and agents

Packaged skills live under [`skills`](skills/).  Provider-neutral roles live under
[`agents`](agents/), with public interchange formats in [`schemas`](schemas/).  A skill
contribution states its preconditions, trigger, canonical transformation, typed output,
exact checks, invoked code, and paper reference.  Agent code proposes or selects typed
transformations; exact evaluators remain the source of ranks, coefficients, kernels,
and residuals.

### Paper and documentation

The paper is maintained separately for arXiv submission and is not distributed in this
repository.  Documentation uses repository-relative links for repository content and
plain section names for the manuscript.  A scientific documentation change identifies whether
it describes:

- an exact identity;
- a checked-in compact certificate;
- an external artifact that is not yet deposited;
- a performance observation; or
- a proposed future extension.

Keep the separately maintained paper, [`docs/PAPER_MAP.md`](docs/PAPER_MAP.md), and code
semantics in agreement.  Do not contribute manuscript PDF, LaTeX source, bibliography,
or paper build products to this repository.

## Exact arithmetic and diagnostics

Scientific acceptance predicates use integers, rational strings, `Fraction`, or an
explicit finite field.  Floating-point calculations may profile performance or suggest
a hypothesis, but they do not establish exact rank, consistency, kernel membership, or
zero residual.

For \(Ax=b\), preserve and test:

- `rank(A)` and `rank([A|b])`;
- canonical pivot and free-column order;
- a particular solution when the system is consistent;
- right-kernel vectors satisfying \(Av=0\); and
- left-obstruction witnesses satisfying \(y^TA=0\) and \(y^Tb\ne0\) when the system is
  inconsistent.

Production changes also preserve the declared prime, seed, \(D_s\), target, routing,
backend, residual, and holdout contracts.

## StageSpecs and artifact schemas

A scientific input belongs in a normalized StageSpec or a hash-bound upstream
artifact.  A StageSpec change creates a new hash.

Artifact contributions follow [`docs/ARTIFACTS.md`](docs/ARTIFACTS.md):

- canonical, timestamp-free scientific serialization;
- lowercase SHA-256 identities;
- explicit sorted parents or upstream hashes;
- immutable published objects;
- volatile runtime data outside the scientific hash;
- schema-version changes for altered serialized meaning; and
- fresh replay for promoted roots.

Do not hand-edit a released certificate to match a desired conclusion.  Regenerate the
artifact from its normalized inputs and verify its new hash.

## Tests

Run the checks appropriate to the change.

Public harness:

```bash
PYTHONPATH=src python3 -m pytest -q tests/test_public_harness.py
```

Release hygiene:

```bash
python3 -m pytest -q tests/test_release_hygiene.py
python3 scripts/release_preflight.py --root .
```

For a domain change, also run its strict builder/verifier pair or compact replay.  Name
the StageSpec, prime or exact domain, and artifact roots in the pull-request report.
Do not launch an unrelated large production job as a general test.

If an optional tool is unavailable, list the skipped check and provide the exact checks
that did run.

## Pull-request structure

Keep a pull request focused.  Its description should include:

1. the problem and affected layer;
2. the normalized inputs or StageSpec;
3. the mathematical or interface change;
4. artifact-schema or hash consequences;
5. exact tests and replay commands with outcomes;
6. paper sections, equations, or certificates affected;
7. external dependencies and their versions; and
8. remaining limitations.

A useful checklist is:

- [ ] The change is within one stated scope.
- [ ] Exact orderings and conventions are explicit.
- [ ] New scientific fields are hash-bound.
- [ ] Tests cover the changed branch and malformed inputs.
- [ ] Repository-relative documentation links resolve.
- [ ] No credential, local path, cache, log, environment, archive, or vendor binary is
      included.
- [ ] The release preflight was run, and pre-existing findings are distinguished from
      new findings.
- [ ] Paper and artifact documentation are updated where needed.

## Large and external data

Do not commit the approximately 13 GB research payload or derived archives.  Before an
archival data release, use an immutable DOI-bearing repository and record:

- concept and version DOIs;
- exact object names and byte sizes;
- archive SHA-256 digests;
- sorted per-file manifests and their digests;
- the source revision and, once public, the arXiv identifier; and
- a clean extraction and replay check.

The current snapshot has no populated external DOI manifest.  Describe the deposit as
planned until the immutable version DOI and checksums exist.  See
[`docs/ARTIFACTS.md`](docs/ARTIFACTS.md).

## Repository hygiene

Follow [`.gitignore`](.gitignore), [`THIRD_PARTY.md`](THIRD_PARTY.md), and the release
preflight rules.

- Use relative repository paths in tracked specifications and documentation.
- Keep credentials and private or unpublished data out of issues, pull requests, logs,
  and artifacts.
- Keep generated caches, virtual environments, package metadata, compiled binaries,
  and tool banners out of the repository.
- Record third-party names, versions, sources, and redistribution terms.
- Preserve unrelated changes in a shared worktree.

## Review standard

Review focuses on exactness, traceability, reproducibility, compatibility, and claim
scope.  A smaller fully verified change is ready before a larger change whose exact
inputs or validation remain unclear.

All participants must follow [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).
