# ADR-0017 — Isolate offline analyzers

- **Status** Proposed, pending Claude approval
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

## Proposed decision

Pilot option 1 via an isolated launcher that accepts only fixed analyzers
and bounded per-scan inputs and output. Keep the launcher and its runtime
access outside the API and application worker. Give offline analyzers no
network. Keep OSV-Scanner separate and evaluate an outbound-only broker
or a pinned offline advisory database before changing its current behavior.

Use Docker Desktop with Linux containers on Windows for parity. Native
Windows subprocesses remain useful for unit tests but do not prove Linux
isolation. Validate denied egress, denied writes, separation from worker
credentials, capped output, timeout and cleanup before rollout.
