"""Refresh advisories without reading any repository data."""

import hashlib
import json
import logging
import re
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

import httpx

from app.analyzers.osv_database import ECOSYSTEMS, ROOT

ORIGIN = "https://osv-vulnerabilities.storage.googleapis.com"
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
logger = logging.getLogger(__name__)


def download(client: httpx.Client, ecosystem: str, target: Path) -> str:
    target.parent.mkdir(parents=True)
    digest = hashlib.sha256()
    size = 0
    with (
        client.stream("GET", f"{ORIGIN}/{ecosystem}/all.zip") as response,
        target.open("wb") as out,
    ):
        response.raise_for_status()
        for chunk in response.iter_bytes():
            size += len(chunk)
            if size > MAX_ARCHIVE_BYTES:
                raise ValueError("oversized OSV archive")
            out.write(chunk)
            digest.update(chunk)
    with ZipFile(target) as archive:
        members = archive.infolist()
        if not members or any(not item.filename.endswith(".json") for item in members):
            raise ValueError("invalid OSV archive")
    return digest.hexdigest()


def refresh(client: httpx.Client, root: Path = ROOT) -> None:
    now = datetime.now(UTC)
    generation = uuid4().hex
    with tempfile.TemporaryDirectory(dir=root) as directory:
        temporary = Path(directory)
        snapshot = temporary / generation
        hashes = {
            ecosystem: download(client, ecosystem, snapshot / "osv-scalibr" / ecosystem / "all.zip")
            for ecosystem in ECOSYSTEMS
        }
        metadata = temporary / "metadata.json"
        metadata.write_text(
            json.dumps(
                {
                    "built_at": now.isoformat(),
                    "ecosystems": ECOSYSTEMS,
                    "sha256": hashes,
                    "generation": generation,
                }
            ),
            encoding="utf-8",
        )
        snapshot.rename(root / generation)
        metadata.replace(root / "metadata.json")
    prune_snapshots(root, generation)


def prune_snapshots(root: Path, current: str) -> None:
    # Keep yesterday's generation available to jobs that opened it before the update.
    cutoff = time.time() - 48 * 3600
    for entry in root.iterdir():
        if (
            entry.name != current
            and re.fullmatch(r"[a-f0-9]{32}", entry.name)
            and not entry.is_symlink()
            and entry.is_dir()
            and entry.stat().st_mtime < cutoff
        ):
            shutil.rmtree(entry)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    with httpx.Client(timeout=httpx.Timeout(30), trust_env=False) as client:
        while True:
            try:
                refresh(client)
                logger.info("OSV database refreshed")
            except (httpx.HTTPError, OSError, ValueError, BadZipFile):
                logger.warning("OSV database refresh failed")
                time.sleep(3600)
            else:
                time.sleep(86400)


if __name__ == "__main__":
    main()
