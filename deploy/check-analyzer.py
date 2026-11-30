"""CI probe. Run from the launcher with two worker-created fixture jobs."""

import os
import sys
from uuid import UUID

import httpx
from redis import Redis
from redis.exceptions import NoPermissionError

from app.workers.launcher import SOCKET, container_spec, remove

JOB = UUID("00000000-0000-4000-8000-000000000001")
PROBE = """
import os
import socket
import sys
from pathlib import Path

for name in ("workspaces", "results"):
    root = Path("/") / name
    assert (root / "own").is_file()
    assert not (root / "other").exists()
    assert not list(root.glob("00000000-*"))

try:
    Path("/workspaces/write").touch()
except OSError:
    pass
else:
    raise AssertionError("writable workspace")

Path("/results/write").touch()
assert not Path("/var/run/docker.sock").exists()
assert not any(key.startswith(("CS_VALKEY_", "CS_REDIS", "CS_GITHUB", "CS_ANTHROPIC",
                               "CS_DATABASE", "POSTGRES")) for key in os.environ)
for host, port in (("1.1.1.1", 443), (sys.argv[1], 5432), (sys.argv[2], 6379)):
    try:
        socket.create_connection((host, port), timeout=2).close()
    except OSError:
        pass
    else:
        raise AssertionError("analyzer reached a forbidden destination")
"""


def check_acl() -> None:
    with Redis.from_url(os.environ["CS_REDIS_URL"], lib_name=None, lib_version=None) as redis:
        for args in (
            ("PING",),
            ("GET", "unrelated"),
            ("BRPOP", "finalize", 1),
            ("LPUSH", "launch", "ignored"),
            ("LPUSH", "celery", "ignored"),
            ("BRPOP", "launch", "celery", 1),
            ("LRANGE", "launch", 0, -1),
        ):
            try:
                redis.execute_command(*args)
            except NoPermissionError:
                pass
            else:
                raise AssertionError(f"unexpected launcher permission for {args[0]}")


def main() -> None:
    check_acl()
    spec = container_spec(JOB, os.environ["CS_LAUNCHER_IMAGE"], os.environ["CS_COMPOSE_PROJECT"])
    # Substitute a fixed CI probe for the scanner while using its actual isolation settings.
    spec["Cmd"] = ["python", "-c", PROBE, *sys.argv[1:]]
    with httpx.Client(
        base_url="http://docker/v1.45",
        transport=httpx.HTTPTransport(uds=SOCKET),
        timeout=15,
    ) as engine:
        response = engine.post("/containers/create", json=spec)
        response.raise_for_status()
        container = response.json()["Id"]
        try:
            engine.post(f"/containers/{container}/start").raise_for_status()
            response = engine.post(f"/containers/{container}/wait")
            response.raise_for_status()
            assert response.json()["StatusCode"] == 0, "analyzer isolation probe failed"
        finally:
            remove(engine, container)


if __name__ == "__main__":
    main()
