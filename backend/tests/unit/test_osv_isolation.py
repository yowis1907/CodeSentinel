import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest
from pydantic import ValidationError

from app.analyzers.dependency_payload import DependencyPayload
from app.analyzers.isolated import ResultPayload
from app.analyzers.models import AnalyzerResult, AnalyzerStatus
from app.analyzers.osv_database import Snapshot, read_snapshot
from app.analyzers.osv_enrichment import enrich_dependencies

PACKAGE = {
    "ecosystem": "PyPI",
    "name": "idna",
    "version": "3.4",
    "manifest_path": "requirements.txt",
    "is_direct": True,
    "scope": "runtime",
    "is_pinned": True,
    "vulnerability_ids": ["TEST-2026-1"],
}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("ecosystem", "NuGet"),
        ("name", "a/b"),
        ("name", "a" * 201),
        pytest.param("name", "ghp_" + "a" * 36, id="credential-shaped-name"),
        ("version", "3.4?secret=x"),
        ("version", "1" * 101),
        ("manifest_path", "../requirements.txt"),
        ("manifest_path", "/etc/file"),
        ("is_direct", "true"),
        ("scope", "anything"),
        ("is_pinned", 1),
        ("vulnerability_ids", ["../escape"]),
        ("vulnerability_ids", ["x"] * 201),
        ("vulnerability_ids", ["a" * 101]),
        ("licenses", ["MIT"]),
    ],
)
def test_invalid_coordinate(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        DependencyPayload.model_validate(PACKAGE | {field: value})


def test_dependencies_only_allowed_for_osv() -> None:
    result = {
        "name": "bandit",
        "status": "ok",
        "findings": [],
        "duration_ms": 0,
        "dropped": 0,
        "artifacts": {"dependencies": [PACKAGE]},
    }
    with pytest.raises(ValueError, match="origin"):
        ResultPayload.model_validate(result).normalize("bandit", 2000)
    result["artifacts"] = {"dependencies": [PACKAGE] * 10_001}
    with pytest.raises(ValidationError):
        ResultPayload.model_validate(result)
    result["artifacts"] = {"database_date": datetime.now(UTC).isoformat()}
    with pytest.raises(ValidationError):
        ResultPayload.model_validate(result)


def test_worker_rejects_modified_archive(tmp_path: Path) -> None:
    generation = "a" * 32
    snapshot = Snapshot(tmp_path / generation, datetime.now(UTC), ("PyPI",))
    archive = snapshot.archive("PyPI")
    archive.parent.mkdir(parents=True)
    archive.write_bytes(b"original")
    (tmp_path / "metadata.json").write_text(
        json.dumps(
            {
                "generation": generation,
                "built_at": snapshot.built_at.isoformat(),
                "ecosystems": ["PyPI"],
                "sha256": {"PyPI": hashlib.sha256(b"original").hexdigest()},
            }
        ),
        encoding="utf-8",
    )
    assert read_snapshot(tmp_path, verify_hashes=True) == snapshot
    archive.write_bytes(b"modified")
    assert read_snapshot(tmp_path, verify_hashes=True) is None


@pytest.mark.parametrize("age", [None, 4])
def test_missing_or_stale_database_is_failed(tmp_path: Path, age: int | None) -> None:
    snapshot = (
        Snapshot(tmp_path, datetime.now(UTC) - timedelta(days=age), ("PyPI",)) if age else None
    )
    result = AnalyzerResult("osv-scanner", AnalyzerStatus.OK)
    with httpx.Client() as client:
        enrich_dependencies(result, client, 2000, snapshot)
    assert result.status is AnalyzerStatus.FAILED
    assert result.error == "osv_database_unavailable"


@pytest.mark.parametrize("available", [True, False])
def test_worker_uses_advisory_id_and_only_sends_coordinates(
    tmp_path: Path, available: bool
) -> None:
    snapshot = Snapshot(tmp_path, datetime.now(UTC), ("PyPI",))
    archive = snapshot.archive("PyPI")
    archive.parent.mkdir(parents=True)
    advisory = {
        "id": "TEST-2026-1",
        "summary": "Trusted advisory",
        "aliases": ["CVE-2099-0012"],
        "database_specific": {"severity": "HIGH"},
        "severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:L/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:H"}],
        "affected": [
            {
                "package": {"ecosystem": "PyPI", "name": "idna"},
                "ranges": [
                    {"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "3.7"}]}
                ],
            }
        ],
    }
    with ZipFile(archive, "w") as output:
        output.writestr("TEST-2026-1.json", json.dumps(advisory))
    result = AnalyzerResult(
        "osv-scanner",
        AnalyzerStatus.OK,
        artifacts={"dependencies": [DependencyPayload.model_validate(PACKAGE)]},
    )

    def license_endpoint(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == "https://api.deps.dev/v3/systems/PYPI/packages/idna/versions/3.4"
        assert request.content == b""
        return (
            httpx.Response(200, json={"licenses": ["BSD-3-Clause"]})
            if available
            else httpx.Response(503)
        )

    with httpx.Client(transport=httpx.MockTransport(license_endpoint)) as client:
        status = enrich_dependencies(result, client, 2000, snapshot)
    assert result.status is AnalyzerStatus.OK
    assert result.findings[0].description == "Trusted advisory"
    report = result.artifacts["dependencies"][0]
    assert report["license_category"] == ("permissive" if available else "unknown")
    assert report["recommended_version"] == "3.7"
    assert report["vulnerabilities"][0]["cvss_score"] == "6.2"
    assert status.status is (AnalyzerStatus.OK if available else AnalyzerStatus.FAILED)
