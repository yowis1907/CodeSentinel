"""Run inside the analyzer container used by CI and E2E."""

import os
import socket
import sys
from pathlib import Path

import redis


def assert_unreachable(host: str, port: int) -> None:
    try:
        connection = socket.create_connection((host, port), timeout=2)
    except OSError:
        return
    connection.close()
    raise AssertionError(f"unexpected network access to port {port}")


assert_unreachable("1.1.1.1", 443)
assert_unreachable("postgres", 5432)
assert_unreachable(sys.argv[1], 5432)
print("External HTTPS and PostgreSQL are unreachable")

try:
    Path("/workspaces/.isolation-check").touch()
except OSError:
    pass
else:
    raise AssertionError("workspace is writable")
print("Workspace writes denied")

for key in (
    "CS_DATABASE_URL",
    "DATABASE_URL",
    "POSTGRES_PASSWORD",
    "CS_GITHUB_TOKEN",
    "GITHUB_TOKEN",
    "CS_ANTHROPIC_API_KEY",
    "ANTHROPIC_API_KEY",
    "CS_VALKEY_WORKER_PASSWORD",
    "CS_VALKEY_API_PASSWORD",
):
    assert key not in os.environ, f"{key} is present"
print("Database, GitHub, AI and trusted broker credentials are absent")

client = redis.Redis.from_url(os.environ["CS_REDIS_URL"], socket_connect_timeout=2, socket_timeout=2)
assert client.ping()
for command in (
    ("GET", "rl:isolation-check"),
    ("SET", "rl:isolation-check", "value"),
    ("LPUSH", "celery", "value"),
    ("LPUSH", "analyzer", "value"),
    ("BRPOP", "finalize", "1"),
    ("HGET", "unacked", "isolation-check"),
):
    try:
        client.execute_command(*command)
    except redis.exceptions.NoPermissionError:
        continue
    raise AssertionError(f"ACL permitted {command[0]} on {command[1]}")
print("Valkey ACL denies unrelated keys and reverse queue access")
