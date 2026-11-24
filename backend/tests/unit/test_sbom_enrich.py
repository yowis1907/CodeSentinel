from typing import Any

from app.services.dependencies import canonical_sha256, enrich_sbom


def sbom() -> dict[str, Any]:
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.7",
        "metadata": {"tools": {"components": [{"name": "syft"}]}},
        "components": [
            {"type": "library", "name": "pyyaml", "version": "5.3", "purl": "pkg:pypi/pyyaml@5.3"},
            {
                "type": "library",
                "name": "Jinja2",
                "purl": "pkg:pypi/Jinja2@2.10?x=1",
                "licenses": [{"license": {"id": "BSD-3-Clause"}}],
            },
            {"type": "file", "name": "/requirements.txt"},
        ],
    }


def dep(name: str, version: str, licenses: list[str]) -> dict[str, Any]:
    return {"ecosystem": "PyPI", "name": name, "version": version, "licenses": licenses}


def test_licenses_added_by_normalized_name_and_version() -> None:
    out = enrich_sbom(sbom(), [dep("PyYAML", "5.3.0", ["MIT"]), dep("jinja2", "2.10", ["X"])])
    pyyaml, jinja, _ = out["components"]
    assert pyyaml["licenses"] == [{"license": {"name": "MIT"}}]
    assert {"name": "codesentinel:license-source", "value": "deps.dev via osv-scanner"} in pyyaml[
        "properties"
    ]
    # Existing licenses from Syft are never overwritten.
    assert jinja["licenses"] == [{"license": {"id": "BSD-3-Clause"}}]
    assert out["metadata"]["tools"]["components"][-1]["name"] == "CodeSentinel"


def test_input_document_is_not_mutated() -> None:
    original = sbom()
    enrich_sbom(original, [dep("pyyaml", "5.3", ["MIT"])])
    assert "licenses" not in original["components"][0]


def test_canonical_hash_ignores_key_order() -> None:
    assert canonical_sha256({"a": 1, "b": [1, 2]}) == canonical_sha256({"b": [1, 2], "a": 1})
    assert canonical_sha256({"a": 1}) != canonical_sha256({"a": 2})
