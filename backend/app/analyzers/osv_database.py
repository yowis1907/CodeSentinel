"""Trusted snapshots of the OSV offline database."""

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from zipfile import BadZipFile, ZipFile

ROOT = Path("/osvdb")
Ecosystem = Literal["PyPI", "npm"]
ECOSYSTEMS: tuple[Ecosystem, ...] = ("PyPI", "npm")
MAX_ADVISORY_BYTES = 1024 * 1024
ID_PATTERN = r"[A-Za-z0-9.:_-]{1,100}"


@dataclass(frozen=True)
class Snapshot:
    root: Path
    built_at: datetime
    ecosystems: tuple[str, ...]

    @property
    def fresh(self) -> bool:
        return timedelta(0) <= datetime.now(UTC) - self.built_at <= timedelta(days=3)

    def archive(self, ecosystem: str) -> Path:
        return self.root / "osv-scalibr" / ecosystem / "all.zip"


def read_snapshot(root: Path = ROOT, *, verify_hashes: bool = False) -> Snapshot | None:
    try:
        with (root / "metadata.json").open("rb") as stream:
            metadata = json.loads(stream.read(4097))
        hashes = metadata["sha256"]
        ecosystems = tuple(metadata["ecosystems"])
        generation = metadata["generation"]
        built_at = datetime.fromisoformat(metadata["built_at"])
        if (
            built_at.tzinfo is None
            or not re.fullmatch(r"[a-f0-9]{32}", generation)
            or not ecosystems
            or len(ecosystems) != len(set(ecosystems))
            or any(ecosystem not in ECOSYSTEMS for ecosystem in ecosystems)
            or not all(re.fullmatch(r"[a-f0-9]{64}", hashes[key]) for key in ecosystems)
        ):
            return None
        snapshot = Snapshot(root / generation, built_at, ecosystems)
        if verify_hashes:
            for ecosystem in ecosystems:
                with snapshot.archive(ecosystem).open("rb") as archive:
                    if hashlib.file_digest(archive, "sha256").hexdigest() != hashes[ecosystem]:
                        return None
        return snapshot
    except (OSError, ValueError, TypeError, KeyError):
        return None


def read_advisory(archive: ZipFile, advisory_id: str) -> dict[str, object] | None:
    if not re.fullmatch(ID_PATTERN, advisory_id):
        return None
    try:
        member = archive.getinfo(f"{advisory_id}.json")
        if member.file_size > MAX_ADVISORY_BYTES:
            return None
        with archive.open(member) as stream:
            record = json.loads(stream.read(MAX_ADVISORY_BYTES + 1))
        if isinstance(record, dict) and record.get("id") == advisory_id:
            return record
    except (KeyError, OSError, ValueError, BadZipFile):
        pass
    return None
