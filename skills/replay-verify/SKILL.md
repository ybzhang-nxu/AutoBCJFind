---
name: replay-verify
description: Verify AutoBCJFind artifact bundles from manifests, hashes, exact certificates, and deterministic replay commands. Use when reviewing a result, preparing a GitHub or archival release, checking that discovery logs are unnecessary, or detecting stale and machine-specific artifacts.
---

# Replay and Verify

## Procedure

1. Start from the bundle manifest, not from a log file.
2. Reject missing, extra, path-escaping, or hash-mismatched required files.
3. Validate schema versions, parent artifact identifiers, basis hashes, coefficient domains, and convention fingerprints.
4. Run the clean replay command in a fresh output directory.
5. Compare semantic certificates exactly; ignore timestamps and declared nondeterministic metadata only when the schema permits it.
6. Recompute key rank, kernel, reconstruction, or residual checks independently.

## Release Boundary

Exclude credentials, absolute local paths, caches, virtual environments, compiled binaries, live run directories, and bulk discovery artifacts. A release may contain compact certificates and point to large archival data by persistent identifier and checksum.

Never interpret a manifest generated after the files changed as proof of provenance. Bind hashes at artifact creation or mark the bundle as a repackaged release.
