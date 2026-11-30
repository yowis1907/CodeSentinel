# ADR-0017 — Isolate offline analyzers

- **Status** Accepted (with modifications). Superseded in part by ADR-0018.
- **Date** 2026-11-25

## Context

Bandit, Ruff, Gitleaks and Syft parse source controlled by a third party.
The worker currently limits their time, environment and output, but its
processes share the worker's filesystem and network. A parser fault can
expose more than the scan input. OSV-Scanner also needs access to advisory
services. The worker itself needs PostgreSQL and Valkey.

## Options

1. Launch a short-lived Linux container per analyzer or per scan. Use
   `network=none`, a read-only root, a read-only bind of only the extracted
   repository, and limited tmpfs or a dedicated result volume. Drop all
   capabilities and run as non-root with CPU, memory, PID and time limits.
   This gives consistent Linux isolation and an auditable image. A Docker
   socket in the application worker would grant host-wide control, so a
   separate constrained launcher would be needed.
2. Use Linux process isolation with mount and network namespaces and a
   bounded writable directory. This avoids container startup overhead and
   a privileged socket. It requires Linux-specific setup and depends on
   host namespace support and runtime restrictions.
3. Keep the existing worker subprocess model. This keeps Windows native
   development simple, but subprocess limits do not isolate the network
   or protect other files visible to the worker.

## Decision

Run a long-lived Compose analyzer using the backend image and a separate
Celery entry point. Reject option 1 because a Docker socket gives host-wide
control and a container launcher would add a privileged component. Reject
option 2 because namespace availability and setup vary by host and add
Linux-specific operational complexity. Keep option 3 for native development
and reject it at production startup.

Ingest on the trusted worker, run Bandit, Ruff, Gitleaks and Syft on the
analyzer queue, and continue on the trusted finalize queue. Tasks publish
continuations without waiting for another task result. The analyzer only joins
an internal network with Valkey and receives a restricted broker identity.
The identity can consume `analyzer` and publish to `finalize`. The trusted
Kombu transport uses the real queue name and rebuilds finalize messages
before acknowledgement bookkeeping. It accepts only a job UUID and the
fixed finalize task. Late or missing work is handled by the scan reaper.

Mount workspaces read-only and exchange bounded JSON over a result volume.
Finalize validates each result, reapplies redaction and derives fingerprints
on the trusted side. ADR-0019 extends the same envelope with a schema version
and strictly validated OSV dependency records. It also runs OSV-Scanner, optional AI review, scoring,
persistence and cleanup.

## Residual risks

The analyzer container serves multiple scans. A compromised analyzer can
read concurrent workspaces, manipulate results or delay processing despite
child recycling. OSV-Scanner remains in the networked worker. Docker Desktop
with Linux containers can exercise the Compose boundary on Windows.
