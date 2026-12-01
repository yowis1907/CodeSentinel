"""Launch one networkless, resource-limited analyzer per scan."""

import base64
import json
import logging
import os
import re
import time
from typing import Any
from uuid import UUID, uuid4

import httpx
from redis import Redis

from app.core.logging import configure_logging
from app.workers.finalize_transport import FINALIZE_QUEUE, FINALIZE_TASK

LAUNCH_QUEUE = "launch"
SOCKET = "/var/run/docker.sock"
WAIT_SECONDS = 600
logger = logging.getLogger(__name__)


def parse_job(raw: bytes) -> UUID | None:
    if len(raw) != 36:
        return None
    try:
        value = raw.decode("ascii")
        job = UUID(value)
        return job if str(job) == value else None
    except ValueError:
        return None


def finalize_message(job: UUID) -> str:
    task_id = str(uuid4())
    body = base64.b64encode(json.dumps([[str(job)], {}, {}]).encode()).decode("ascii")
    return json.dumps(
        {
            "body": body,
            "content-type": "application/json",
            "content-encoding": "utf-8",
            "headers": {"task": FINALIZE_TASK, "id": task_id, "ignore_result": True},
            "properties": {
                "delivery_tag": task_id,
                "body_encoding": "base64",
                "delivery_info": {"exchange": "", "routing_key": FINALIZE_QUEUE},
            },
        }
    )


def container_spec(job: UUID, image: str, project: str) -> dict[str, Any]:
    return {
        "Image": image,
        "Cmd": ["python", "-m", "app.workers.analyzer_job", str(job)],
        "User": "10001:10001",
        "Env": ["CS_WORKSPACE_ROOT=/workspaces", "CS_RESULTS_ROOT=/results"],
        "Labels": {"codesentinel.job": str(job), "codesentinel.project": project},
        "Healthcheck": {"Test": ["NONE"]},
        "HostConfig": {
            "ReadonlyRootfs": True,
            "Tmpfs": {"/tmp": "rw,nosuid,nodev,noexec,size=512m"},  # noqa: S108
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
                    "Source": f"{project}_{volume}",
                    "Target": f"/{volume}",
                    "ReadOnly": volume != "results",
                    "VolumeOptions": {"NoCopy": True, "Subpath": str(job)},
                }
                for volume in ("workspaces", "results")
            ]
            + [
                {
                    "Type": "volume",
                    "Source": f"{project}_osvdb",
                    "Target": "/osvdb",
                    "ReadOnly": True,
                    "VolumeOptions": {"NoCopy": True},
                }
            ],
        },
    }


def remove(engine: httpx.Client, container: str) -> None:
    response = engine.delete(f"/containers/{container}", params={"force": "true"})
    if response.status_code != 404:
        response.raise_for_status()


def clean_orphans(engine: httpx.Client, project: str) -> None:
    response = engine.get(
        "/containers/json",
        params={
            "all": "true",
            "filters": json.dumps(
                {"label": ["codesentinel.job", f"codesentinel.project={project}"]}
            ),
        },
    )
    response.raise_for_status()
    for item in response.json():
        labels = item["Labels"]
        job = labels.get("codesentinel.job", "")
        if labels.get("codesentinel.project") == project and parse_job(job.encode()) is not None:
            remove(engine, item["Id"])


def run_job(engine: httpx.Client, job: UUID, image: str, project: str) -> None:
    start = time.monotonic()
    response = engine.post("/containers/create", json=container_spec(job, image, project))
    response.raise_for_status()
    container = response.json()["Id"]
    exit_code: int | None = None
    try:
        engine.post(f"/containers/{container}/start").raise_for_status()
        response = engine.post(f"/containers/{container}/wait", timeout=WAIT_SECONDS)
        response.raise_for_status()
        exit_code = response.json()["StatusCode"]
    except httpx.TimeoutException:
        response = engine.post(f"/containers/{container}/kill")
        if response.status_code not in (404, 409):
            response.raise_for_status()
    finally:
        remove(engine, container)
        logger.info(
            "analyzer finished",
            extra={
                "scan_id": str(job),
                "exit_code": exit_code,
                "duration_ms": round(1000 * (time.monotonic() - start)),
            },
        )


def main() -> None:
    configure_logging("INFO")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    image = os.environ["CS_LAUNCHER_IMAGE"]
    project = os.environ["CS_COMPOSE_PROJECT"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project):
        raise ValueError("invalid Compose project name")
    if os.environ.get("CS_ENVIRONMENT") == "production" and not re.fullmatch(
        r"[^\s@]+@sha256:[0-9a-f]{64}", image
    ):
        raise ValueError("production launcher requires a digest-pinned image")
    if os.environ.get("CS_ENVIRONMENT") == "production" and not re.fullmatch(
        r"[0-9]+", os.environ.get("CS_DOCKER_SOCKET_GID", "")
    ):
        raise ValueError("production launcher requires an explicit Docker socket GID")
    with (
        httpx.Client(
            base_url="http://docker/v1.45",
            transport=httpx.HTTPTransport(uds=SOCKET),
            trust_env=False,
        ) as engine,
        Redis.from_url(
            os.environ["CS_REDIS_URL"], lib_name=None, lib_version=None, socket_timeout=10
        ) as broker,
    ):
        clean_orphans(engine, project)
        while True:
            item = broker.brpop(LAUNCH_QUEUE, timeout=5)
            if item is None:
                continue
            if not isinstance(item, tuple | list) or len(item) != 2 or item[0] != b"launch":
                continue
            job = parse_job(item[1])
            if job is None:
                continue
            try:
                run_job(engine, job, image, project)
            except httpx.HTTPError:
                logger.warning("analyzer launch failed", extra={"scan_id": str(job)})
            broker.lpush(FINALIZE_QUEUE, finalize_message(job))


if __name__ == "__main__":
    main()
