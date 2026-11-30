# ADR-0018 — Run one analyzer container per scan

- **Status** Accepted
- **Date** 2026-11-30

## Decision

The trusted worker ingests each repository and publishes its canonical UUID to
`launch`. A separate launcher consumes that queue and creates one container
from its configured backend image. Production requires a digest reference.
The app uses HTTPX over the Docker Unix socket because HTTPX is already
locked and the small set of Engine API calls can use an explicit API version
and the native volume-subpath field.

The launcher uses a fixed command and resource limits. The UUID selects
only matching directory names under the Compose workspace and result volumes.
Docker Engine 26+ is required. The workspace and OSV data are mounted
read-only. The result mount is writable. The analyzer has no network or
broker credential, drops all capabilities, runs as UID 10001 with a read-only
root and a bounded temporary filesystem, and has no Docker socket.
The launcher waits up to ten minutes, kills timed-out runs, removes the
container, and publishes a validated finalize continuation. It removes
labelled orphan containers from its own Compose project at startup.

## Residual risks

With rootful Docker, a compromised launcher means host root. Only the
launcher has the socket and its only queue input is a canonical UUID.
It runs read-only on an internal network. The launcher never mounts or
parses scanned repositories. Prefer rootless Docker and a dedicated host
account. A successful analyzer or kernel escape remains an isolation risk.
The worker reaper handles queue loss and interrupted scans.
