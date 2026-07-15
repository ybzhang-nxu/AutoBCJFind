# Artifacts, release data, and external deposits

AutobcjFind separates compact verification data from large production intermediates.
Version 0.1 carries normalized specifications, selected compact certificates, sparse
affine-family data, replay code, and backend input files.  The separately maintained
manuscript is intended for arXiv submission and is not part of the GitHub package.  Large
row stores, expanded maps, proof ledgers, reduction caches, and some upstream records
named by the certificates are absent.  The approximately 13 GB production payload is
deferred to a v0.2 archival data release.

The scientific identity of an object is its canonical content and its ordered
dependencies.  A filename is a locator, not an identity.

## Artifact envelope

Paper Appendix E, Eq. `artifact-schema`, gives the logical fields of a promoted
artifact:

```text
artifact_type
schema_version
stage_spec_hash
skill_id
upstream_hashes
diagnostic_payload
content_hash
```

The paper-level fields are implemented directly by `ResearchArtifactEnvelope` in
[`research.py`](../src/autobcjfind/research.py) and the strict
[`research-artifact-envelope.schema.json`](../schemas/research-artifact-envelope.schema.json).
Its `content_hash` covers every other top-level field, and the reference
`ResearchHarness` binds the charter and compiled-problem hashes as upstream inputs.
For `artifact_type: research-diagnostic`, both the Python contract and JSON Schema
require a typed diagnostic payload; the Python verifier additionally matches the
payload's stage hash to the envelope and requires its compiled-problem hash among the
upstream dependencies.

The affine-demo implementation in [`artifacts.py`](../src/autobcjfind/artifacts.py)
retains a smaller schema version 1 for backward compatibility:

```json
{
  "schema_version": 1,
  "kind": "diagnostic-state",
  "payload": {},
  "parents": ["<64 lowercase hexadecimal characters>"],
  "content_hash": "<64 lowercase hexadecimal characters>"
}
```

The public harness stores each StageSpec, diagnostic, proposal, and completed run as a
separate object.  A diagnostic names its StageSpec parent, a proposal names its
diagnostic parent, a refined StageSpec names its proposal parent, and the run root
names the final StageSpec and accept proposal.  The final diagnostic is embedded in the
run payload and is also reachable as the proposal parent.  Objects are written
atomically to `kind/content_hash.json`, and reusing a path with different bytes is
rejected.

The compatibility scientific implementation in
[`artifact_dag.py`](../src/autobcj_minireplay/artifact_dag.py) also uses schema version
1, with fields suited to released StageSpec-bound bundles:

```json
{
  "schema_version": 1,
  "artifact_type": "ExampleArtifact",
  "spec_hash": "<64 lowercase hexadecimal characters>",
  "payload": {},
  "upstream_hashes": [],
  "content_hash": "<64 lowercase hexadecimal characters>",
  "metadata": {}
}
```

`spec_hash` is the StageSpec hash.  A skill identifier, diagnostic state, and more
specific scientific fields are stored inside the typed `payload` in this compatibility
schema.  `metadata` is optional and is excluded from `content_hash`; timestamps,
hostnames, log paths, and wall times belong there.  Any value that can change a
scientific conclusion belongs in the hashed payload.

The public-core content hash covers:

```text
schema_version, kind, payload, parents
```

The compatibility content hash covers:

```text
schema_version, artifact_type, spec_hash, payload, upstream_hashes
```

The paper-level research content hash covers:

```text
artifact_type, schema_version, stage_spec_hash, skill_id,
upstream_hashes, diagnostic_payload
```

All implementations sort and deduplicate parent hashes, reject unknown top-level
fields, reject non-finite numbers and non-JSON Python objects, serialize JSON with
stable key order and separators, and compute a lowercase SHA-256 digest.  The public
core additionally canonicalizes exact rationals as unique integer or `numerator/denominator`
strings before hashing a StageSpec.

The research envelope promotes `stage_spec_hash`, `skill_id`, and `diagnostic_payload`
to top-level fields without reinterpreting either established version-1 compact hash.
The three envelope families have separate schema identifiers and remain explicit at
their API boundaries.

## Dependency graph

An artifact names every direct scientific input by content hash.  A bundle manifest
names every member by logical path, artifact type, StageSpec hash, content hash, and
upstream hashes.  Verification checks:

1. every envelope against its schema and recomputed content hash;
2. every manifest member against the corresponding object;
3. closure of all upstream references;
4. uniqueness of content hashes and logical paths;
5. absence of dependency cycles; and
6. the declared root set and upstream-first topological order.

The public [`ArtifactStore`](../src/autobcjfind/artifacts.py) verifies each immutable
object and its parent-hash syntax.  [`make_bundle_manifest`](../src/autobcj_minireplay/artifact_dag.py) and
[`verify_bundle_manifest`](../src/autobcj_minireplay/artifact_dag.py) implement these
closure checks for the compatibility schema.  Stage-specific certificate modules add
stronger payload validation for basis, reconstruction, Stage--S, and amplitude
objects.

## v0.1 checked-in release

The compact release is under [`release/`](../release/).

```text
release/
├── certificates/
│   ├── basis/
│   ├── reconstruction/
│   ├── validation/
│   ├── representative/
│   ├── stage-s/
│   ├── integrals/
│   └── amplitudes/
└── affine-family/
    └── qds-affine-cas/
```

The checked-in release is a compact snapshot.  It contains:

- compact basis and independent-audit certificates;
- modular reconstruction summaries;
- sparse rational vectors and rational-lift manifests;
- sealed validation certificates;
- representative-coordinate bridge certificates;
- the compact Stage--S theorem certificate;
- integral-basis and amplitude certificates; and
- selected clean-replay summaries associated with these objects.

These files make the v0.1 claims inspectable and content-addressed.  They do not supply
every upstream object required to regenerate the full five-point calculation from
scratch.  In particular, a hash mentioned by a specification or certificate is not a
local evidence object unless a file with that scientific identity is actually included
in `release/`.

The compact Q-sector golden bundle is stored separately in
[`examples/golden/q5`](../examples/golden/q5/).  Kira and FIRE inputs are in
[`ibp/`](../ibp/).

### Repository boundary checks

[`release_preflight.py`](../scripts/release_preflight.py) enforces the compact-release
boundary before publication.  It checks the allowed top-level layout and required
policy files, rejects files of 20 MiB or more, rejects archive and generated-cache
formats, limits release JSON to declared certificate and affine-family locations, and
scans text for machine-local paths and possible credentials without echoing matched
secrets.  Its regression suite is
[`test_release_hygiene.py`](../tests/test_release_hygiene.py).

The preflight size and archive rules are the operational reason the approximately
13 GB production payload must remain outside Git.  Version 0.1 contains no
external DOI, external manifest, or checksum list for that payload.  Before archival
publication as v0.2, the compact Git release must record the published version DOI,
manifest metadata, exact byte sizes, and checksums.

## Ancillary data model

Paper Appendix F, Eq. `ancillary-layout`, defines six logical groups:

| Logical group | Contents | Distribution |
|---|---|---|
| `spec/` | Conventions, basis order, arithmetic profiles, and acceptance predicates | Git repository |
| `vectors/` | \(x^{(0)}\), \(x^{(1)}\), and \(k_1,\ldots,k_{207}\) | compact sparse form in Git; expanded forms planned for the external archive |
| `maps/` | Raw/standard/orbit, graph, color, cut, and source maps | compact certificates in Git; expanded maps planned externally |
| `certificates/` | Exact residuals, proof ledgers, and manifests | compact certificates in Git; full ledgers planned externally |
| `replay/` | Regenerators and independent verification scripts | Git repository |
| `research/` | Row stores, reduction tables, caches, extended diagnostics, and performance records | planned v0.2 external DOI deposit |

The compact data expose the reported vectors, summaries, selected certificates, and
the standalone Q-sector compatibility replay.  They do not by themselves support the
complete minimal verification sequence stated in Appendix F, because several ordered
maps and upstream records are absent.  The v0.2 external data are intended to support
that complete sequence, full regeneration, alternate representative choices,
performance studies, and inspection of large intermediate maps.

## The approximately 13 GB v0.2 production archive

The large production artifacts are absent from the v0.1 Git tree and have no published
DOI or checksum manifest.  The v0.2 archival plan is to publish them
through a repository that assigns persistent DOIs, supports versioned immutable
deposits, and preserves the deposited byte streams.  Zenodo or an institutional data
repository with equivalent DOI and versioning guarantees is suitable.

The planned deposit uses two identifiers:

- a **concept DOI** identifies the AutobcjFind data collection across releases;
- a **version DOI** identifies the exact archive used by one paper/repository release.

The archival scientific manifest will bind the version DOI.  The concept DOI may be
used on a project landing page.  A DOI is recorded only after publication of the
immutable version.

### Archive partition

The approximately 13 GB payload should be divided by scientific role rather than by
arbitrary byte offsets.  A recommended deposit contains:

```text
autobcjfind-maps-<release>.tar.zst
autobcjfind-reconstruction-rows-<release>.tar.zst
autobcjfind-stage-s-ledgers-<release>.tar.zst
autobcjfind-amplitude-reductions-<release>.tar.zst
autobcjfind-research-manifest-<release>.json
SHA256SUMS
```

This partition lets a reader download the maps and proof ledgers without also
downloading every reduction cache.  A single archive is also valid when the selected
repository handles a 13 GB object reliably.  Every object receives its own byte size
and SHA-256 digest.

### External manifest

The future deposit and archival repository release must use the same machine-readable
manifest.  Its minimum structure is:

```json
{
  "schema_version": 1,
  "collection": "AutobcjFind research artifacts",
  "release": "v0.2",
  "concept_doi": "<published concept DOI>",
  "version_doi": "<published version DOI>",
  "paper_identifier": "<published arXiv identifier>",
  "source_revision": "<immutable source revision>",
  "objects": [
    {
      "logical_role": "maps",
      "filename": "autobcjfind-maps-<release>.tar.zst",
      "media_type": "application/zstd",
      "bytes": "<exact integer>",
      "sha256": "<64 lowercase hexadecimal characters>",
      "content_manifest_sha256": "<per-file manifest digest>"
    }
  ]
}
```

The released manifest must contain concrete values.  Angle-bracket placeholders are
documentation only.  `source_revision` identifies an immutable repository revision or
source archive; a branch name is insufficient.  Each archive also contains a per-file
manifest with relative POSIX path, uncompressed byte size, and SHA-256 digest.

The external manifest must itself be hashed.  Its digest must be recorded in the
repository release metadata and in the paper ancillary-data statement.  When
repository policy permits, the archival release should also check the small manifest
and `SHA256SUMS` file into `release/`.

### Packaging rules

Before deposit:

1. materialize a clean staging tree containing only declared data;
2. use relative POSIX paths and reject symlinks that escape the staging root;
3. remove caches that cannot contribute to replay or inspection;
4. generate a sorted per-file manifest with exact byte sizes and SHA-256 digests;
5. create the archives with stable path order and normalized ownership metadata;
6. compute archive-level SHA-256 digests after compression;
7. verify all per-file and archive-level digests from a second process; and
8. test extraction and at least the relevant replay subset in a clean directory.

One reproducible GNU tar invocation is:

```bash
tar --sort=name \
    --mtime='UTC 1970-01-01' \
    --owner=0 --group=0 --numeric-owner \
    --format=posix \
    -I 'zstd -19 -T1' \
    -cf autobcjfind-maps-<release>.tar.zst maps/
```

The published archive bytes and their checksums are authoritative.  Repacking the same
files creates a new byte object and requires a new archive checksum.

### Download and verification

After publication, readers will obtain the files from the version DOI landing page or
its repository API.  A download is accepted only after checking exact byte size and
SHA-256.  For example:

```bash
sha256sum --check SHA256SUMS
```

Verify the archive checksum before extraction.  After extraction, verify the per-file
manifest.  Then point the StageSpec external-input entry at the verified local object.
The local path is runtime metadata; the version DOI, logical role, byte size, and
checksum are scientific inputs.

Mirrors are permitted.  A mirror is interchangeable only when the downloaded bytes
have the same SHA-256 digest.  A changed archive is a new artifact and requires a new
version DOI or an explicit replacement record from the data repository.

## v0.2 release manifest requirements

The full archival release targeted for v0.2 is complete when its compact and external
objects are described by one dependency-closed manifest.  For every object the
manifest records:

- logical path or external logical role;
- artifact type and schema version;
- StageSpec or specification hash;
- direct upstream content hashes;
- exact byte size;
- SHA-256 digest;
- producing code revision and tool version; and
- DOI version and archive checksum for externally hosted data.

The manifest also identifies its roots: the affine-family result, Stage--S theorem,
representative bridge, amplitude validations, and fresh-replay result.  It may record
the separately published arXiv identifier for bibliographic binding, but the paper is
not a GitHub release object.

## Minimal and full verification

### v0.1 compact verification

Compact verification uses only the Git release and can check:

1. checked-in bundle and rational-lift manifests, local artifact envelope hashes, and
   file integrity;
2. the values and upstream identities recorded by the compact basis, reconstruction,
   validation, representative, Stage--S, integral, and amplitude certificates;
3. the sparse rational vector collection and its checked-in lift manifests;
4. public affine-harness behavior and artifact tamper detection; and
5. the standalone Q-sector golden replay.

Without the deferred ordered matrices and proof ledgers, v0.1 does not promise to
recompute \(AK=0\), the full Stage--S reduction, every amplitude comparison, or the
complete dependency graph from primary production inputs.

### v0.2 full verification

Full verification will additionally download the external versioned archive and:

1. rebuild expanded quotient, orbit, graph, cut, and source maps;
2. inspect or recompute the modular row stores;
3. replay full Stage--S proof ledgers;
4. reuse the checked-in Kira and FIRE inputs with the recorded toolchain; and
5. compare fresh canonical outputs with the release roots.

The full workflow may be expensive.  It becomes a public replay claim only after the
v0.2 DOI, checksums, dependency-closed manifest, and reader instructions are present.

## Artifact promotion

A research output is promoted to the release graph after:

1. schema validation;
2. exact local checks;
3. canonical serialization;
4. upstream closure;
5. content-hash verification;
6. independent validation when required by its StageSpec; and
7. fresh-process replay of the promoted roots.

Failed or exploratory artifacts may remain in a research store.  They are not release
roots.  Search transcripts, temporary logs, worker caches, and timing data may be kept
as metadata or external research records; they do not replace exact certificates.

## Retention and schema evolution

- Published release objects are immutable.
- A corrected object receives a new content hash and release version.
- Schema migrations preserve the old verifier and state the transformation explicitly.
- The compatibility namespace remains capable of reading the schemas referenced by
  released manifests.
- External data are retained under their version DOI for at least the preservation
  period guaranteed by the selected repository.
- A compact release never depends on an unversioned personal path, mutable cloud link,
  or “latest” directory.

The code/research boundary is described in [RESEARCH_CODE.md](RESEARCH_CODE.md), and
the claim-level mapping is in [PAPER_MAP.md](PAPER_MAP.md).
