# Paper-to-code map for draft v3

This document maps the 15 July 2026 v3 manuscript,
*Constructing the Inverse Problem: Adaptive Exact Reconstruction of One-Loop
Five-Gluon BCJ Numerators*, to AutobcjFind v0.1.  The authors are Lin Mai and Yaobo
Zhang.  The manuscript PDF and LaTeX source are maintained separately for arXiv
submission and are intentionally absent from the GitHub package.  The arXiv identifier
will be added after publication.  Section names and equation labels below refer to the
v3 manuscript rather than a repository-local source tree.

The map distinguishes four evidence levels:

- **public reference** means executable, problem-independent code under
  [`src/autobcjfind`](../src/autobcjfind/);
- **five-point implementation** means domain code and specifications under
  [`src/autobcj_minireplay`](../src/autobcj_minireplay/) and
  [`specs/research`](../specs/research/);
- **v0.1 compact evidence** means an object actually checked in under
  [`release`](../release/) or [`examples/golden/q5`](../examples/golden/q5/); and
- **v0.2 production evidence** means expanded maps, row stores, proof ledgers, caches,
  or upstream records planned for the approximately 13 GB archival deposit.

Version 0.1 does not claim a standalone replay of the complete five-point production
calculation.  A code reference or a hash recorded in a specification is not treated as
a checked-in evidence object unless the corresponding file is present in `release/`.

## Compiler notation and implementation boundary

The manuscript compiles a scientific charter and mutable stage specification to

\[
\mathcal P_\sigma=(A,b;\mathcal S;\mathcal T),\qquad
A_C=\mathsf{Cut}_C\,\mathsf{Prop}\,\mathsf{Jac}\,\mathsf{Build}.
\]

| Paper object | AutobcjFind v0.1 realization |
|---|---|
| Scientific charter \(\Omega\) | Public [`ScientificCharter`](../src/autobcjfind/research.py), [`scientific-charter.schema.json`](../schemas/scientific-charter.schema.json), and a checked-in example |
| Mutable stage \(\sigma_t\) | Public [`ResearchStageSpec`](../src/autobcjfind/research.py) and [`research-stagespec.schema.json`](../schemas/research-stagespec.schema.json); stage-specific five-point YAML remains under [`specs/research`](../specs/research/) |
| \(\mathsf{Build}\) | [`full_basis_quotient.py`](../src/autobcj_minireplay/full_basis_quotient.py) |
| \(\mathsf{Jac}\) | [`full_basis_evaluator.py`](../src/autobcj_minireplay/full_basis_evaluator.py) and [`graph_color_registry.py`](../src/autobcj_minireplay/graph_color_registry.py) |
| \(\mathsf{Prop}\) | Quotient, orbit, routing, graph, and denominator maps in the five-point implementation |
| \(\mathsf{Cut}_C\) and \(b_C\) | [`full_basis_cut_lhs.py`](../src/autobcj_minireplay/full_basis_cut_lhs.py), target modules, and the selected production specification |
| \(\mathcal S\) | [`stage_s_generic_residual_theorem.py`](../src/autobcj_minireplay/stage_s_generic_residual_theorem.py) and related `stage_s_*` modules |
| \(\mathcal T\) | Sealed cut validation, independent reductions, helicity benchmarks, physical limits, and replay checks selected by the domain specifications |

The public research evaluator exposes the generic paper-level charter, a hash-bound
`CompiledProblem(A,b;S;T)`, ranks, a particular point, left obstructions, the complete
left and right kernels, \(L^Tb\), used-system residuals, \(\mathcal S(K)\), and
independent \(\mathcal T\) residuals.  Charter, stage, and compiled problem also
cross-bind the exact coefficient field.  The
checked-in quotient demo accepts a nonzero classified kernel.  This is the exact generic
contract; the optimized five-point compiler and its 207-vector production data remain
domain-specific.

## Section 1: Introduction

| Paper object | Repository correspondence | Evidence level |
|---|---|---|
| Eqs. `chartered-inverse-problem`, `intro-affine-fiber` | Architecture and state boundaries in [`ARCHITECTURE.md`](ARCHITECTURE.md); exact affine primitives in [`models.py`](../src/autobcjfind/models.py) and [`exact.py`](../src/autobcjfind/exact.py) | Public reference plus five-point specifications |
| Eq. `intro-left-obstruction` | Exact left-obstruction construction in [`exact.py`](../src/autobcjfind/exact.py); domain use in the basis and layered solver | Public reference |
| Constraint-first relation to inverse CHY construction | Scientific motivation in the manuscript; no separate software artifact is claimed | Narrative only |
| Eqs. `raw-quotient-balance`, `rank-staircase-intro`, `nullity-207-intro` | Basis and reconstruction certificates | v0.1 compact evidence |
| Eqs. `main-affine-family`, `stage-s-kernel-zero-intro`, `known-membership-intro` | Sparse affine family, Stage--S certificate, and representative bridge under [`release`](../release/) | v0.1 compact evidence, with expanded ledgers deferred |

## Section 2: Four-point inverse problem

The symbolic four-point derivation is supplied in the paper.  Its matrix logic is the
small-scale model for the public exact evaluator:

| Paper object | Repository correspondence | Evidence level |
|---|---|---|
| Eq. `fourpoint-constraint-matrix` | General rational matrix model in [`models.py`](../src/autobcjfind/models.py) | Public reference abstraction |
| Eqs. `fourpoint-left-kernel`, `fourpoint-left-compatibility` | Normalized left-obstruction witnesses in [`exact.py`](../src/autobcjfind/exact.py) | Public reference abstraction |
| Eqs. `fourpoint-affine-family`, `fourpoint-right-kernel` | Particular solution and ordered right-kernel calculation in [`exact.py`](../src/autobcjfind/exact.py) | Public reference abstraction |
| Column and row feedback analogues | [`stagespec_left_obstruction.yaml`](../examples/stagespec_left_obstruction.yaml) and [`stagespec_right_kernel.yaml`](../examples/stagespec_right_kernel.yaml) | Executable toy examples, not a dedicated symbolic four-point replay |

## Section 3: One-loop BCJ reconstruction as a compiled specification

| Paper object | Code and specification | Evidence level |
|---|---|---|
| Cubic graphs, antisymmetry, Jacobi, routing | [`graph_color_registry.py`](../src/autobcj_minireplay/graph_color_registry.py), [`graph_color_assembly.py`](../src/autobcj_minireplay/graph_color_assembly.py), and [`graph_color_registry_5pt.yaml`](../specs/research/graph_color_registry_5pt.yaml) | Five-point implementation/specification |
| Eqs. `generalized-cut`, `cut-linear-row` | [`full_basis_cut_lhs.py`](../src/autobcj_minireplay/full_basis_cut_lhs.py) and layered solver | Five-point implementation |
| Eqs. `right-kernel-meaning`, `left-obstruction-meaning` | [`linear_algebra.py`](../src/autobcj_minireplay/linear_algebra.py) and public [`exact.py`](../src/autobcjfind/exact.py) | Exact implementation |
| Eqs. `scientific-charter`, `compiled-scientific-problem`, `compile-evaluate-stage` | Public [`ScientificCharter`, `ResearchStageSpec`, and `CompiledProblem`](../src/autobcjfind/research.py), with domain compilers supplying the five-point object | Executable generic v0.1 contract plus domain implementation |
| Eqs. `ansatz-quotient`, `orbit-map`, `compiled-factorization` | Basis, evaluator, cut compiler, and layered solver | Five-point implementation |
| Eq. `prescription-hypothesis` | Tested by the exact nonzero witness under [`release/certificates/amplitudes`](../release/certificates/amplitudes/) | v0.1 compact evidence for the stated component |

## Section 4: Agent-assisted adaptive construction

| Paper object | Repository correspondence | Evidence level |
|---|---|---|
| Eqs. `adaptive-charter`, `adaptive-stage-spec`, `adaptive-compile` | Public research contracts in [`research.py`](../src/autobcjfind/research.py), strict schemas, quotient-aware example, and five-point domain YAML | Executable generic v0.1 contract plus domain specialization |
| Eq. `adaptive-diagnostic` | Public `ResearchDiagnosticState` combines ranks/null spaces from [`exact.py`](../src/autobcjfind/exact.py) with \(L^Tb\), used-system residuals, \(\mathcal SK\), and independent residuals | Unified generic implementation; production records extend it |
| Eq. `adaptive-revision-tests` | [`obstruction-columns`](../skills/obstruction-columns/SKILL.md), [`ambiguity-rows`](../skills/ambiguity-rows/SKILL.md), and [`stage-s-classification`](../skills/stage-s-classification/SKILL.md) | Packaged skill contracts; only row/column transforms are wired into the public demo |
| Eq. `adaptive-stage-transition` | [`agent.py`](../src/autobcjfind/agent.py), [`skills.py`](../src/autobcjfind/skills.py), [`harness.py`](../src/autobcjfind/harness.py) | Public reference |
| Scientist/agent/skill/harness/compiler/evaluator roles | Provider-neutral profiles under [`agents`](../agents/) and packaged skills under [`skills`](../skills/) | v0.1 configuration and documentation |
| Recorded column transition: 300 obstructions to zero | Repeated-contact fields in [`FullBasisQuotientCertificate.json`](../release/certificates/basis/FullBasisQuotientCertificate.json) and [`layered_full_numerator_solver_5pt.yaml`](../specs/research/layered_full_numerator_solver_5pt.yaml) | Compact summary; full witness block deferred |
| Recorded row transition: rank 916/nullity 211 to rank 920/nullity 207 | Reconstruction batch and clean summary under [`release/certificates/reconstruction`](../release/certificates/reconstruction/) | v0.1 compact evidence |
| Recorded quotient transition: \(646=350+296\) and \(\mathcal Sk_a=0\) | [`stage_s_generic_residual_theorem_5pt.yaml`](../specs/research/stage_s_generic_residual_theorem_5pt.yaml) and compact Stage--S certificate | Compact summary; full proof ledger deferred |

## Section 5: Adaptive column design

| Paper object | Code and specification | Checked-in evidence |
|---|---|---|
| Eqs. `contact-generators`, `contact-ansatz`, `layer-power-counting` | [`full_basis_quotient.py`](../src/autobcj_minireplay/full_basis_quotient.py); [`full_basis_quotient_5pt.yaml`](../specs/research/full_basis_quotient_5pt.yaml) | Basis certificate |
| Eq. `raw-basis-dim`: 17,824 raw columns | Deterministic raw-pool enumeration | [`FullBasisQuotientCertificate.json`](../release/certificates/basis/FullBasisQuotientCertificate.json) |
| Eqs. `phi-rank-nullity`, `standard-layer-counts`: \(17824=10724+7100\) | Quotient and independent enumeration | Basis and independent-audit certificates |
| Eq. `quotient-section` | Projection, section, and normal-form transforms in the basis compiler | Compact certificate summary; expanded maps deferred |
| Eqs. `orbit-dimension`, `orbit-master-ansatz` | Signed-orbit construction in the basis compiler and layered solver | Compact dimension records; expanded orbit dictionary deferred |
| Eqs. `simple-descendant`, `free-lie-relations`, `free-lie-compiler` | [`full_basis_evaluator.py`](../src/autobcj_minireplay/full_basis_evaluator.py) | Five-point implementation |

## Section 6: Adaptive row design and visibility

| Paper object | Code and specification | Checked-in evidence |
|---|---|---|
| Eq. `tree-side-target` and explicit cut rows | Layered solver, production runner, and selected target modules | Source/specification; expanded ordered rows deferred |
| Eqs. `cut-filtration`, `visibility-barcode-general` | [`layered_full_numerator_solver.py`](../src/autobcj_minireplay/layered_full_numerator_solver.py) and [`layered_full_numerator_production.py`](../src/autobcj_minireplay/layered_full_numerator_production.py) | Rank barcode 547, 812, 916, 920 in reconstruction certificates |
| Eqs. `obstruction-column-score`, `kernel-row-score` | Public deterministic skills and domain selection logic | Public toy examples plus compact transition summaries |
| Eq. `sealed-validation-equations` | [`layered_sealed_validation.py`](../src/autobcj_minireplay/layered_sealed_validation.py); [`layered_sealed_validation_5pt.yaml`](../specs/research/layered_sealed_validation_5pt.yaml) | Compact validation records |
| Three-polarization/Q-sector visibility | [`stage04i`](../src/autobcj_minireplay/stage04i/) and [`replay.py`](../src/autobcj_minireplay/replay.py) | Golden bundle in [`examples/golden/q5`](../examples/golden/q5/) |

The Q-sector bundle is the standalone compatibility replay in v0.1.  It illustrates
visibility and exact feedback; it is not the full 1,127-coordinate reconstruction.

## Section 7: Exact solution fiber and observable quotient

| Paper object | Code and specification | Checked-in evidence |
|---|---|---|
| Eqs. `rank-nullity-theorem`, `solution-affine-space` | Layered solver and production replay | Reconstruction manifest and clean summary |
| Eqs. `canonical-particular`, `canonical-kernel-vector` | Fixed pivot/free convention in the layered solver | Sparse rational affine family and manifests |
| Eqs. `particular-kernel-ds`, `general-ds-affine-family` | [`layered_qds_affine_lift.py`](../src/autobcj_minireplay/layered_qds_affine_lift.py); [`layered_qds_affine_lift_5pt.yaml`](../specs/research/layered_qds_affine_lift_5pt.yaml) | [`qds-affine-cas`](../release/affine-family/qds-affine-cas/) |
| Eq. `known-coordinate-bridge` | [`full_basis_affine_candidate_current_formula_coordinate_bridge.py`](../src/autobcj_minireplay/full_basis_affine_candidate_current_formula_coordinate_bridge.py) | Representative certificate, known vector, projection, coordinates, and clean summary |
| Eqs. `observable-equivalence-relation`, `observable-deformation-space` | Stage--S compiler and theorem module | Compact theorem certificate |
| Eqs. `stage-s-row-split`, `stage-s-direction-theorem`, `kernel-in-readout-kernel` | [`stage_s_generic_residual_theorem.py`](../src/autobcj_minireplay/stage_s_generic_residual_theorem.py); corresponding StageSpec | Compact certificate for all 207 directions; expanded ledgers deferred |

The number 207 is the exact nullity of the completed 1,127-column cut system:

\[
1127-\operatorname{rank}A=1127-920=207.
\]

The cut representation is not unique.  The manuscript's closure statement is that the
observable deformation space vanishes because the declared map annihilates the full
ordered kernel; it is not the public demo's full-rank acceptance condition.

## Section 8: Downstream validation and map-dependent equality

| Paper object | Code and specification | Checked-in evidence |
|---|---|---|
| Eqs. `source-integrals`, `ibp-identity`, `ibp-reduction` | Regular integrand/source maps, [`integral_basis.py`](../src/autobcj_minireplay/integral_basis.py), Kira and FIRE adapters | Selected integral-basis certificate and compact backend inputs |
| Eq. `eleven-master-basis` | [`canonical_integral_basis.py`](../src/autobcj_minireplay/canonical_integral_basis.py) | [`CanonicalIntegralBasisV2Certificate.json`](../release/certificates/integrals/CanonicalIntegralBasisV2Certificate.json) |
| Eq. `path-ab-square` | Kira, FIRE, and cut-extraction implementations | Backend inputs in [`ibp`](../ibp/); full reduction tables deferred |
| Helicity and physical-limit tests | [`helicity_kinematics.py`](../src/autobcj_minireplay/helicity_kinematics.py), [`factorization_kinematics.py`](../src/autobcj_minireplay/factorization_kinematics.py), and target modules | Selected compact amplitude certificates |
| Eqs. `s-equivalence-versus-prescriptions`, `p2-nonzero-witness` | Prescription-specific source and projection modules | Exact nonzero witness under [`release/certificates/amplitudes`](../release/certificates/amplitudes/) |

## Section 9: Summary and outlook

The summary combines claims mapped above.  Proposed extensions are not v0.1 release
roots.  The production-data and complete archival-manifest work described in the
outlook belongs to v0.2.

## Appendix A: Homological interpretation

The two-term complex, obstruction/deformation cohomology, forward-correction operator,
and row-extension sequence organize linear-algebra operations already implemented in
[`exact.py`](../src/autobcjfind/exact.py) and the row/column skills.  Version 0.1 does
not expose a separate homological-algebra API or certificate type.

## Appendices B--D: conventions, exact arithmetic, and algorithms

| Appendix | Manuscript topic | Repository correspondence |
|---|---|---|
| B: conventions | Conventions and registries | Domain specifications, graph/routing registries, [`helicity_kinematics.py`](../src/autobcj_minireplay/helicity_kinematics.py) |
| C: exact arithmetic | Exact arithmetic and rational reconstruction | [`linear_algebra.py`](../src/autobcj_minireplay/linear_algebra.py), [`rational_reconstruction.py`](../src/autobcj_minireplay/rational_reconstruction.py), rational-lift certificates |
| D: algorithms | Algorithms and pseudocode | Basis compiler, layered solver, validation, Stage--S, representative bridge, and public reference loop |

## Appendix E: Agent-assisted implementation workflow

| Paper object | v0.1 realization | Boundary |
|---|---|---|
| Eq. `stagespec-fields` | [`ScientificCharter`](../src/autobcjfind/research.py), [`ResearchStageSpec`](../src/autobcjfind/research.py), their strict schemas, and checked-in examples | Executable generic paper-level contract; five-point compilers remain domain-specific |
| Eq. `normalized-state-transition` | Public models, typed skills, rule agent, and iterative harness | Executable for already-compiled rational systems |
| Eq. `harness-compiled-state` | Public [`CompiledProblem`](../src/autobcjfind/research.py) for exact `(A,b;S;T)` plus the five-point compiler and layered solver | Generic public contract plus domain implementation |
| Eq. `skill-contract` | Twelve packaged skills under [`skills`](../skills/) | Only three simple transforms are wired into the public reference harness |
| Eq. `exact-diagnostic-state` | Public [`ResearchDiagnosticState`](../src/autobcjfind/research.py) records the affine diagnostic, \(L^Tb\), used-system residuals, \(S(K)\), particular and kernel \(T\) residuals, and replay-verified completion decision | Unified exact-rational generic schema; production diagnostics extend it |
| Eq. `artifact-schema` | Public [`ResearchArtifactEnvelope`](../src/autobcjfind/research.py), compact [`ArtifactStore`](../src/autobcjfind/artifacts.py), and compatibility [`artifact_dag.py`](../src/autobcj_minireplay/artifact_dag.py) | The paper's top-level fields now have a direct v0.1 schema |

## Appendix F: Implementation replay and released files

Version 0.1 includes source, specifications, sparse rational vectors, selected compact
certificates, public tests, release-hygiene checks, and the compact Q-sector replay.  It
does not include all ordered matrices, expanded maps, production row stores, proof
ledgers, or reduction tables described by the appendix, and therefore does not promise
the appendix's complete standalone replay sequence.  The v0.1/v0.2 partition is defined
in [`ARTIFACTS.md`](ARTIFACTS.md).

## Appendix G: Evidence index

| Checked-in v0.1 path | Main claim |
|---|---|
| [`release/certificates/basis`](../release/certificates/basis/) | Raw/standard quotient dimensions and independent audit |
| [`release/certificates/reconstruction`](../release/certificates/reconstruction/) | Layered ranks, pivot/free signatures, rank 920, nullity 207 |
| [`release/affine-family/qds-affine-cas`](../release/affine-family/qds-affine-cas/) | Sparse rational particular vectors and ordered kernel family |
| [`release/certificates/validation`](../release/certificates/validation/) | Selected sealed-validation manifest and clean summary |
| [`release/certificates/representative`](../release/certificates/representative/) | Published-representative coordinate membership |
| [`release/certificates/stage-s`](../release/certificates/stage-s/) | Compact complete-kernel theorem certificate |
| [`release/certificates/integrals`](../release/certificates/integrals/) | Canonical integral-basis certificate |
| [`release/certificates/amplitudes`](../release/certificates/amplitudes/) | Selected benchmark and nonzero prescription witness |

Some roots named in Appendix G occur in v0.1 only as upstream hashes in a checked-in
specification or certificate.  In particular, full Stage--S record indexes and clean
ledgers, the representative-equivalence composition record, complete direct/cut
reduction agreement records, ready/clean amplitude roots, and the 48-setting comparison
bundle are not themselves bundled as v0.1 evidence objects.  They must not be described
as locally replayable until they are deposited and bound by the v0.2 manifest.

## Maintenance rule

When a manuscript equation, specification, artifact schema, or implementation path
moves, update this map in the same release.  A new claim receives a row identifying its
normalized inputs, implementation entry point, checked-in evidence level, and any
deferred production object.  Never upgrade a source-code reference or upstream hash to
“released evidence” without checking in the record or binding it through the published
v0.2 manifest.
