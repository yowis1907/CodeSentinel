import json
from uuid import UUID

import httpx
import pytest

from app.workers import launcher
from app.workers.finalize_transport import trusted_finalize

JOB = UUID("00000000-0000-4000-8000-000000000001")


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"{}",
        b"../etc/passwd",
        b"f" * 37,
        b"f" * 32,
        b"\xff" * 36,
        b"FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF",
        str(JOB).encode() + b"\n",
    ],
)
def test_reject_noncanonical_launch(raw: bytes) -> None:
    assert launcher.parse_job(raw) is None


def test_fixed_container_spec() -> None:
    assert launcher.parse_job(str(JOB).encode()) == JOB
    spec = launcher.container_spec(JOB, "example:dev", "project")
    assert {key: value for key, value in spec.items() if key != "HostConfig"} == {
        "Image": "example:dev",
        "Cmd": ["python", "-m", "app.workers.analyzer_job", str(JOB)],
        "User": "10001:10001",
        "Env": ["CS_WORKSPACE_ROOT=/workspaces", "CS_RESULTS_ROOT=/results"],
        "Labels": {"codesentinel.job": str(JOB), "codesentinel.project": "project"},
        "Healthcheck": {"Test": ["NONE"]},
    }
    assert spec["HostConfig"] == {
        "ReadonlyRootfs": True,
        "Tmpfs": {"/tmp": "rw,nosuid,nodev,noexec,size=512m"},
        "CapDrop": ["ALL"],
        "SecurityOpt": ["no-new-privileges:true"],
        "NetworkMode": "none",
        "NanoCpus": 1_000_000_000,
        "Memory": 1024**3,
        "MemorySwap": 1024**3,
        "PidsLimit": 128,
        "AutoRemove": False,
        "LogConfig": {"Type": "none"},
        "Mounts": [
            {
                "Type": "volume",
                "Source": f"project_{name}",
                "Target": f"/{name}",
                "ReadOnly": name != "results",
                "VolumeOptions": {
                    "NoCopy": True,
                    **({"Subpath": str(JOB)} if name != "osvdb" else {}),
                },
            }
            for name in ("workspaces", "results", "osvdb")
        ],
    }
    message = launcher.finalize_message(JOB)
    assert trusted_finalize(json.loads(message)) is not None


def test_run_kills_and_removes_after_timeout() -> None:
    requests = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append((request.method, request.url.path))
        if request.url.path.endswith("/wait"):
            raise httpx.ReadTimeout("test timeout")
        return httpx.Response(200, json={"Id": "container"})

    with httpx.Client(base_url="http://docker", transport=httpx.MockTransport(handle)) as client:
        launcher.run_job(client, JOB, "example:dev", "project")
    assert requests == [
        ("POST", "/containers/create"),
        ("POST", "/containers/container/start"),
        ("POST", "/containers/container/wait"),
        ("POST", "/containers/container/kill"),
        ("DELETE", "/containers/container"),
    ]


def test_startup_cleans_only_project_job_orphans() -> None:
    removed = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "DELETE":
            removed.append(request.url.path)
            assert request.url.params["force"] == "true"
            return httpx.Response(204)
        assert json.loads(request.url.params["filters"]) == {
            "label": ["codesentinel.job", "codesentinel.project=project"]
        }
        return httpx.Response(
            200,
            json=[
                {
                    "Id": "job",
                    "Labels": {"codesentinel.job": str(JOB), "codesentinel.project": "project"},
                },
                {
                    "Id": "other",
                    "Labels": {"codesentinel.job": str(JOB), "codesentinel.project": "other"},
                },
            ],
        )

    with httpx.Client(base_url="http://docker", transport=httpx.MockTransport(handle)) as client:
        launcher.clean_orphans(client, "project")
    assert removed == ["/containers/job"]
