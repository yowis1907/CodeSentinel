# Security Policy

## Project status

CodeSentinel is a personal software engineering project. Version 1.0.0 is
the first release. It has **not** been independently audited; the
[internal self-review](docs/SECURITY_AUDIT.md) is not an independent audit.
Do not rely on it as your only security control.

## Supported versions

Only the latest release receives security fixes. Fixes ship as a new patch
or minor release; older releases are not patched.

| Version | Supported |
|---------|-----------|
| 1.0.x | Yes |
| < 1.0 (pre-release `main`) | No |

Release images are signed with cosign. See
[verify a release](docs/RELEASE_CHECKLIST.md#verify-a-release).

## Reporting a vulnerability

Please **do not** open a public issue for security problems.

Report privately through GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
on this repository (**Security → Report a vulnerability**).

Please include:

- affected component and version or commit,
- steps to reproduce or a proof of concept,
- impact as you understand it.

Do not include real third-party secrets or personal data in reports.

## What to expect

- Acknowledgement within 7 days.
- An initial assessment within 14 days.
- Credit in the release notes, if you want it, once a fix is released.

This is a volunteer project; timelines are goals, not guarantees.

## Scope

In scope: this repository's code, Docker configuration, CI and release
workflows, and the published release images.

Out of scope: vulnerabilities in third-party scanners (report them upstream),
findings CodeSentinel reports about *other* repositories, and denial of
service through traffic volume.

## Security design

See [docs/SECURITY_ARCHITECTURE.md](docs/SECURITY_ARCHITECTURE.md),
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) and
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
