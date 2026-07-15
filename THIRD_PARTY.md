# Third-party software and research inputs

This file records the boundary between AutobcjFind release material and external tools.
It is an attribution and packaging note, not a replacement for a project license. The
maintainers must choose and add an AutobcjFind `LICENSE` file before a public software
release.

## External executables

Some replay and validation paths can call Kira, FIRE, Wolfram Language, FORM, Fermat, or
Singular and its algebraic dependencies (including FLINT, NTL, GF2X, and CDDLib). These
programs are obtained independently from their publishers and remain governed by their
own licenses and terms. Their source trees, installers, binary packages, shared
libraries, license-controlled kernels, and generated tool banners are not distributed
as part of the AutobcjFind release.

The `ibp/` directory contains human-readable problem definitions and wrapper inputs; it
does not authorize redistribution of any solver executable. A release should record the
tool name, version, upstream location, and input/output content hashes needed for replay,
without embedding a machine-local installation.

## Python ecosystem

Development and optional replay environments may use PyYAML, pytest, psutil, mpmath,
SymPy, and python-flint. These packages are installed from their upstream distributions
and are not vendored in this repository. Each remains subject to its upstream license.
Virtual environments, wheel caches, package metadata copied from an environment, and
compiled extension modules are excluded from release archives.

## Papers, formulas, and derived data

The separately maintained manuscript and the research specifications cite the amplitude, color--kinematics,
unitarity, CHY, forward-limit, and integral-reduction literature from which conventions,
targets, and comparison formulas are drawn. Bibliographic attribution does not imply
that third-party article PDFs, figures, or supplementary archives may be redistributed.
Only material for which the maintainers hold distribution rights should be committed;
otherwise the repository should provide a DOI or publisher/arXiv link and a checksum.

AutobcjFind's released JSON files are normalized certificates, manifests, and declared
exact rational vectors produced by the project. They do not include third-party
executables. Raw solver logs and transient scratch outputs are intentionally outside the
release boundary.

## Adding a dependency or data source

Before adding third-party code, a binary, a figure, a dataset, or a copied text passage:

1. record its upstream project or publication and exact version;
2. verify that redistribution is permitted and preserve required notices;
3. state whether the item was copied, modified, or generated;
4. keep executable dependencies outside the repository when an install recipe suffices;
5. run `python scripts/release_preflight.py --root .` on the proposed release tree.
