# Security Policy

## Project status

CodeSentinel is a personal software engineering project in active development.
It has **not** been independently audited. Do not rely on it as your only
security control.

## Supported versions

Until the first release, only the latest commit on `main` receives fixes.

| Version | Supported |
|---------|-----------|
| `main` (pre-release) | Yes |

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

In scope: this repository's code, Docker configuration and CI workflows.

Out of scope: vulnerabilities in third-party scanners (report them upstream),
findings CodeSentinel reports about *other* repositories, and denial of
service through traffic volume.

## Security design

See [docs/SECURITY_ARCHITECTURE.md](docs/SECURITY_ARCHITECTURE.md) and
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md).
