# Deployment

This guide runs CodeSentinel on one Linux host with Docker Compose and the
production override `docker-compose.prod.yml`. For local development, see the
[README](../README.md).

CodeSentinel has **not** been independently audited. Read
[Limitations](LIMITATIONS.md) and the [threat model](THREAT_MODEL.md) before
exposing it to other people.

## Requirements

- Linux host with Docker Engine 26+ and Docker Compose 2.24+ (`!reset` support).
- 4 vCPU, 8 GB RAM and 20 GB free disk. The container limits add up to
  about 6.5 CPUs and 4.7 GB of memory. The worker (2 CPUs, 2 GB) and the
  analyzer (1 CPU, 1 GB) are the largest. The
  [load baseline](PERFORMANCE.md) used 1 CPU and 512 MiB for the API.
- A domain name and a TLS reverse proxy on the same host (example below).
- Outbound HTTPS from the host. See [Network](#network).

## Services

| Service | Role | Network access |
|---------|------|----------------|
| `web` | nginx: UI and same-origin `/api` proxy | Published on `127.0.0.1:8080` only |
| `api` | FastAPI | Internal |
| `worker` | Ingestion, licenses, finalization | Internal with outbound HTTPS |
| `launcher` | Starts and removes one Docker container per scan | Internal broker network and Docker socket |
| Analyzer job | Bandit, Gitleaks, Ruff, Syft and offline OSV-Scanner | Network disabled |
| `osv-db` | Daily OSV snapshot refresh into the `osvdb` volume | Outbound advisory HTTPS |
| `beat` | Periodic tasks (fails stale scans) | Internal |
| `migrate` | One-shot `alembic upgrade head` | Internal |
| `postgres` | Database (`pgdata` volume) | Internal |
| `valkey` | Broker and rate limits, ACL users per role | Internal |

## Configuration

Create `.env` next to the Compose files. Never commit it.

```bash
cp .env.example .env
chmod 600 .env
```

Generate every secret with a strong random source, for example:

```bash
openssl rand -hex 32
```

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `CS_BACKEND_IMAGE` | Yes | — | Backend image, for example `ghcr.io/yowis1907/codesentinel-backend:1.0.0@sha256:…` |
| `CS_WEB_IMAGE` | Yes | — | Web image, pinned the same way |
| `POSTGRES_USER` | Yes | — | Database user |
| `POSTGRES_PASSWORD` | Yes | — | Database password (random, 32+ characters) |
| `POSTGRES_DB` | No | `codesentinel` | Database name |
| `CS_VALKEY_API_PASSWORD` | Yes | — | Valkey `api` user |
| `CS_VALKEY_WORKER_PASSWORD` | Yes | — | Valkey `worker` user |
| `CS_VALKEY_LAUNCHER_PASSWORD` | Yes | — | Valkey `launcher` user |
| `CS_VALKEY_BEAT_PASSWORD` | Yes | — | Valkey `beat` user |
| `CS_DOCKER_SOCKET_PATH` | No | `/var/run/docker.sock` | Engine socket on the host |
| `CS_DOCKER_SOCKET_GID` | Yes | — | Launcher supplementary group. Run `stat -c %g /var/run/docker.sock` on the Docker host (use the configured socket path for rootless Docker). |
| `CS_TRUSTED_PROXY_CIDRS` | Recommended | empty | Addresses or CIDRs of the TLS proxy, comma-separated |
| `CS_GITHUB_TOKEN` | No | empty | GitHub token with **no scopes**; only raises API rate limits |
| `CS_ANTHROPIC_API_KEY` | No | empty | Enables the opt-in AI review (ADR-0007, ADR-0014) |
| `CS_AI_MODEL` | No | `claude-opus-5-5` | Model for the AI review |
| `CS_LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |

The production override sets these values itself:

- `CS_ENVIRONMENT=production` and `CS_COOKIE_SECURE=true`;
- HSTS on every response;
- no interactive API docs.

Valkey refuses to start in production unless the four Valkey passwords are
distinct, alphanumeric and at least 32 characters long. It also rejects the
development defaults. Settings in `backend/app/core/config.py` such as scan
limits and rate limits can be overridden with `CS_<NAME>`. Add them under the
service's `environment` in a local override file.

The AI review sends short, redacted code excerpts of flagged findings to
Anthropic, only for scans where the user opts in. Secrets are never sent. Leave
`CS_ANTHROPIC_API_KEY` empty to disable the review completely.

## TLS reverse proxy

`web` listens on `127.0.0.1:8080` only. Put a TLS proxy in front of it on the
same host. The proxy must **overwrite** `X-Forwarded-For` with the peer
address. Example with Caddy (automatic certificates):

```caddyfile
codesentinel.example.com {
    reverse_proxy 127.0.0.1:8080 {
        header_up X-Forwarded-For {remote_host}
    }
}
```

Example with nginx:

```nginx
server {
    listen 443 ssl;
    http2 on;
    server_name codesentinel.example.com;
    ssl_certificate     /etc/letsencrypt/live/codesentinel.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/codesentinel.example.com/privkey.pem;
    client_max_body_size 64k;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
    }
}
server {
    listen 80;
    server_name codesentinel.example.com;
    return 301 https://$host$request_uri;
}
```

Docker publishes `127.0.0.1:8080` through its proxy, so `web` sees the proxy
on the Docker bridge gateway, not `127.0.0.1`. Set `CS_TRUSTED_PROXY_CIDRS` to
that gateway. You can read it with
`docker network inspect codesentinel_default --format '{{(index .IPAM.Config 0).Gateway}}'`.
Without the setting, all clients share one address in the per-IP login and
registration limits. One noisy client can then lock out everyone. The web
container refuses `0.0.0.0/0`, `::/0` and malformed entries. Trust the
narrowest range that works. Local processes on the host that connect to
`127.0.0.1:8080` directly can also set the header, so keep untrusted
workloads off the host.

Session cookies are `Secure`, so the UI works only over HTTPS in production.

## Network

- **Inbound:** only the TLS proxy (443, and 80 for redirects). Keep 5432,
  6379, 8000 and 8080 closed on the host firewall. The production override
  publishes only `web`, and only on localhost.
- **Outbound, from `worker`:** `api.github.com` and `codeload.github.com`
  (tarballs), and `api.deps.dev` (license coordinates).
- **Outbound, from `osv-db`:** `osv-vulnerabilities.storage.googleapis.com`.
- **Outbound, from `worker`, only if the AI review is enabled:**
  `api.anthropic.com`.
- **`launcher`:** uses an internal network to reach Valkey. Only this service
  mounts the Docker socket.
- **Analyzer job:** runs with networking disabled and the job's workspace,
  result directory and offline database mounted.

If you restrict egress with a host firewall, allow the upstream destinations
above. The updater refreshes its named `osvdb` volume on startup and daily.
It keeps the previous snapshot if downloading either archive fails. The
launcher may start before the first download completes. Missing snapshots
and snapshots older than three days make scans partial.

## Docker socket and rootless Engine

Prefer a rootless Docker Engine under a dedicated deployment account. Enable
its systemd user service and use its Docker context. Set
`CS_DOCKER_SOCKET_PATH` to that daemon's socket, normally
`$XDG_RUNTIME_DIR/docker.sock`. The launcher runs as UID 10001 and requires
read/write permission on the socket itself. Set `CS_DOCKER_SOCKET_GID` to
the socket's group as mapped into the container user namespace. For a
rootful daemon, obtain the value with `stat -c %g /var/run/docker.sock`.
For rootless Docker, the daemon account's primary group normally maps to
container GID 0. Confirm group access and resource-limit support in the
rootless context before starting the stack. A compromise of the launcher
against rootful Docker grants host root.

When upgrading from the long-lived analyzer, wait for running scans to
finish, remove the old analyzer service with Compose `--remove-orphans`,
and provide the separate launcher and beat broker passwords.

## First start

```bash
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"
$COMPOSE pull
$COMPOSE up -d
$COMPOSE ps
curl -fsS http://127.0.0.1:8080/api/v1/health/ready
```

`migrate` runs once and must exit with code 0 before `api` starts. Check it
with `$COMPOSE ps --all migrate`.

There is no administrator role. Every account sees only its own repositories
and scans. Registration is open to anyone who can reach the UI. For a private
deployment, restrict access at the TLS proxy, for example with an IP
allowlist or SSO in front.

Verify the release images before the first start. See
[Release checklist](RELEASE_CHECKLIST.md#verify-a-release).

## Upgrade

1. Read the [changelog](../CHANGELOG.md) for the new version.
2. Back up the database (next section).
3. Set `CS_BACKEND_IMAGE` and `CS_WEB_IMAGE` to the new digests in `.env`.
4. Run `$COMPOSE pull && $COMPOSE up -d`. `migrate` applies new migrations
   before `api`, `worker` and `beat` start.
5. Check `$COMPOSE ps --all` and `/api/v1/health/ready`.
   `GET /api/v1/health` reports the running version.

**Rollback:** set the previous image digests and restore the backup taken in
step 2. Downgrade migrations exist, but they are not tested. Do not rely on
`alembic downgrade` for production data.

Scans still running during an upgrade may fail. `beat` marks stale scans as
failed. Users can start them again.

## Backup and restore

Back up the `pgdata` database. The `workspaces` and `results` volumes hold
temporary scan data. They do not need a backup.

Run these in a Linux shell. Windows PowerShell 5.1 corrupts binary output
redirection.

```bash
$COMPOSE exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > "codesentinel-$(date +%F).dump"
```

The dump contains account data, including password hashes, and every finding.
Secret findings are stored redacted. Encrypt the dump and keep it off the host.

Restore into a running stack:

```bash
$COMPOSE stop api worker beat analyzer web
$COMPOSE exec -T postgres sh -c \
  'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' \
  < codesentinel-2026-11-25.dump
$COMPOSE up -d
```

Restore only a dump from the same or an older release. `migrate` upgrades an
older schema on start.

## Monitoring

- `GET /api/v1/health`: liveness and version. It does not touch dependencies.
- `GET /api/v1/health/ready`: readiness. It returns 503 when the database
  does not answer.
- `docker compose ps`: `worker`, `analyzer` and `beat` have no HTTP health
  check. Watch their state and restart count.
- Logs are JSON lines on stdout, one object per event, rotated by Docker
  (10 MB × 5 files per container). Read them with `$COMPOSE logs`. Logs never
  contain secrets in full, session tokens or passwords. The tests cover the
  redaction (see [Security architecture](SECURITY_ARCHITECTURE.md)).

## Known limits

The full list is in [Limitations](LIMITATIONS.md). These matter most for a
deployment:

- One analyzer container serves every scan, one at a time. A repository that
  exploited a scanner bug could tamper with the results of later scans in the
  same container (ADR-0017).
- OSV-Scanner runs on the networked worker, not in the isolated analyzer.
- Registration is open; there is no admin role or account approval.
- One host only. No high availability, and Valkey state is not persisted.
- The AI review was tested with a fake client, not against the live API.

## Registration approval

After migrations complete, create the first administrator from a trusted
terminal. Keep the generated password in a password manager. To supply your
own password, pipe it from a secure input source and use `-T`.

```sh
docker compose run --rm api python -m app.cli create-admin --email admin@example.com
docker compose run --rm api python -m app.cli promote-admin --email operator@example.com
```

Use the same Compose files and project name as the running deployment.
Promotion requires an active, approved account and revokes its sessions.
The API logs a startup warning when there is no active administrator.
Pending registrations expire after `CS_PENDING_REGISTRATION_TTL_DAYS` days
(default 30).

Set `CS_SMTP_HOST` and `CS_SMTP_FROM` to enable email. The worker requires
STARTTLS and verifies the SMTP server's certificate. Set `CS_SMTP_PORT`
(default 587) and, if the server requires authentication, `CS_SMTP_USER`
and `CS_SMTP_PASSWORD`. Set `CS_PUBLIC_BASE_URL` to the public console
origin. Allow the worker to reach the SMTP host and port. An email failure
does not affect the registration or the in-app notification.
