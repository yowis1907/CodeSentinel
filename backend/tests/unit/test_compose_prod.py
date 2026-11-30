"""The production Compose override keeps internal services off the host network."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
BACKEND_SERVICES = ("migrate", "api", "worker", "beat", "launcher", "osv-db")
LONG_RUNNING = ("postgres", "valkey", "api", "worker", "beat", "launcher", "osv-db", "web")
BASE_ENV = {
    "POSTGRES_USER": "codesentinel",
    "POSTGRES_PASSWORD": "test-only",
    "CS_BACKEND_IMAGE": "ghcr.io/example/codesentinel-backend:1.0.0",
    "CS_WEB_IMAGE": "ghcr.io/example/codesentinel-web:1.0.0",
}


def _render(tmp_path: Path, values: dict[str, str]) -> subprocess.CompletedProcess[str]:
    docker = shutil.which("docker")
    if docker is None:
        pytest.skip("docker CLI is not installed")
    env_file = tmp_path / "prod.env"
    env_file.write_text("".join(f"{k}={v}\n" for k, v in values.items()), encoding="utf-8")
    # Shell variables win over --env-file; drop ours so the result is deterministic.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CS_", "POSTGRES_"))}
    command = [docker, "compose", "--env-file", str(env_file)]
    command += ["-f", str(ROOT / "docker-compose.yml"), "-f", str(ROOT / "docker-compose.prod.yml")]
    command += ["config", "--format", "json"]
    result = subprocess.run(  # noqa: S603 - fixed argument list, no shell
        command, capture_output=True, text=True, cwd=ROOT, env=env, timeout=60, check=False
    )
    if result.returncode != 0 and "is not a docker command" in result.stderr:
        pytest.skip("docker compose plugin is not installed")
    return result


@pytest.fixture(scope="module")
def services(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    result = _render(tmp_path_factory.mktemp("compose"), BASE_ENV)
    assert result.returncode == 0, result.stderr
    rendered: dict[str, Any] = json.loads(result.stdout)["services"]
    return rendered


def test_only_web_is_published_on_localhost(services: dict[str, Any]) -> None:
    published = {name for name, svc in services.items() if svc.get("ports")}
    assert published == {"web"}
    assert [p["host_ip"] for p in services["web"]["ports"]] == ["127.0.0.1"]


def test_released_images_are_used_without_host_builds(services: dict[str, Any]) -> None:
    assert not [name for name, svc in services.items() if "build" in svc]
    for name in BACKEND_SERVICES:
        assert services[name]["image"] == BASE_ENV["CS_BACKEND_IMAGE"]
    assert services["web"]["image"] == BASE_ENV["CS_WEB_IMAGE"]


def test_production_mode_everywhere(services: dict[str, Any]) -> None:
    for name in (*BACKEND_SERVICES, "valkey", "web"):
        assert services[name]["environment"]["CS_ENVIRONMENT"] == "production", name
    for name in ("migrate", "api", "worker", "beat"):
        assert services[name]["environment"]["CS_COOKIE_SECURE"] == "true", name


def test_launcher_stays_isolated_without_upstream_credentials(services: dict[str, Any]) -> None:
    launcher = services["launcher"]
    assert set(launcher["networks"]) == {"launcher"}
    leaked = {"CS_DATABASE_URL", "CS_GITHUB_TOKEN", "CS_ANTHROPIC_API_KEY", "POSTGRES_PASSWORD"}
    assert not leaked & set(launcher["environment"])
    assert {
        name
        for name, service in services.items()
        if any(mount["target"] == "/var/run/docker.sock" for mount in service.get("volumes", []))
    } == {"launcher"}


def test_restart_and_bounded_logs(services: dict[str, Any]) -> None:
    for name in LONG_RUNNING:
        assert services[name]["restart"] == "unless-stopped", name
    assert services["migrate"]["restart"] == "no"
    for name, svc in services.items():
        assert svc["logging"]["driver"] == "json-file", name
        assert svc["logging"]["options"]["max-size"] == "10m", name


@pytest.mark.parametrize("missing", ["CS_BACKEND_IMAGE", "CS_WEB_IMAGE", "POSTGRES_PASSWORD"])
def test_required_values_fail_closed(tmp_path: Path, missing: str) -> None:
    values = {k: v for k, v in BASE_ENV.items() if k != missing}
    result = _render(tmp_path, values)
    assert result.returncode != 0
    assert missing in result.stderr
