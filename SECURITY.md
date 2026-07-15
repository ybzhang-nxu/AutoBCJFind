# Security policy

## Supported versions

AutobcjFind is currently a research release. Security fixes are applied to the latest
public revision; historical snapshots and separately deposited research artifacts are
immutable and are not patched in place.

## Reporting a vulnerability

Please use GitHub's private **Report a vulnerability** form on the repository's
**Security** tab. Do not include credentials, private data, unpublished artifacts, or a
working exploit in a public issue. If private vulnerability reporting is unavailable,
contact the corresponding author through the public contact information attached to the
latest paper release and request a private reporting channel.

Include the affected revision or artifact hash, the minimal reproduction conditions,
the expected impact, and whether the report concerns code execution, path disclosure,
credential handling, or certificate integrity. Maintainers will acknowledge a report as
soon as practical, coordinate validation and remediation, and credit reporters who wish
to be named.

If a credential may have been exposed, revoke or rotate it with the provider before
reporting. Repository history and generated archives must be treated as exposed once
published; deleting a file in a later commit is not sufficient remediation.

## Scope notes

The repository invokes optional third-party symbolic-algebra and integration tools.
Their security policies and executables are maintained upstream. Reports about an
AutobcjFind wrapper, unsafe command construction, release packaging, artifact parsing,
or integrity verification are in scope. Vulnerabilities solely in an unmodified
third-party executable should also be reported to that project's maintainers.

The JSON certificates and rational vectors are data, not trusted executable input.
Consumers should verify published hashes, enforce size limits, and avoid loading release
data through unsafe object-deserialization formats.
