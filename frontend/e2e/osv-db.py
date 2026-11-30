"""Seed a small, offline OSV snapshot for E2E using the updater's layout."""

import io
import json
from zipfile import ZipFile

import httpx

from app.workers.osv_updater import refresh


def fixture(request: httpx.Request) -> httpx.Response:
    ecosystem = request.url.path.split("/")[1]
    package = "idna" if ecosystem == "PyPI" else "fixture"
    advisory_id = "GHSA-jjg7-2v4v-x38h" if ecosystem == "PyPI" else "TEST-2026-1"
    record = {
        "id": advisory_id,
        "modified": "2026-01-01T00:00:00Z",
        "summary": "Offline scanner test advisory",
        "aliases": ["CVE-2024-3651"] if ecosystem == "PyPI" else [],
        "affected": [
            {
                "package": {"ecosystem": ecosystem, "name": package},
                "versions": ["3.6"] if ecosystem == "PyPI" else ["1.0.0"],
            }
        ],
    }
    archive = io.BytesIO()
    with ZipFile(archive, "w") as output:
        output.writestr(f"{advisory_id}.json", json.dumps(record))
    return httpx.Response(200, content=archive.getvalue())


if __name__ == "__main__":
    with httpx.Client(transport=httpx.MockTransport(fixture)) as client:
        refresh(client)
