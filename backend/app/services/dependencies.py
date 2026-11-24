"""Persist the dependency inventory, advisories and SBOM produced by analyzers."""

import copy
import hashlib
import json
from collections import Counter
from typing import Any

from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version
from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.analyzers.models import AnalyzerResult
from app.models.dependency import Dependency, DependencyVulnerability, SbomRecord, Vulnerability
from app.models.scan_job import ScanJob

MAX_DEPENDENCIES = 10_000
LICENSE_SOURCE = "deps.dev via osv-scanner"


def _version_key(version: str | None) -> Version | str:
    if not version:
        return ""
    try:
        # Version objects hash and compare without trailing zeros: 5.3 == 5.3.0.
        return Version(version)
    except InvalidVersion:
        return version


def _package_key(ecosystem: str, name: str, version: str | None) -> tuple[str, str, Version | str]:
    return (ecosystem.lower(), canonicalize_name(name), _version_key(version))


def _purl_key(purl: str) -> tuple[str, str, Version | str] | None:
    # pkg:<type>/<name>@<version>[?qualifiers][#subpath]
    if not purl.startswith("pkg:") or "@" not in purl:
        return None
    body = purl[4:].split("?", 1)[0].split("#", 1)[0]
    kind, _, rest = body.partition("/")
    name, _, version = rest.rpartition("@")
    return _package_key(kind, name.rsplit("/", 1)[-1], version)


def enrich_sbom(sbom: dict[str, Any], dependencies: list[dict[str, Any]]) -> dict[str, Any]:
    """Add licenses reported by deps.dev to SBOM components that have none."""
    enriched = copy.deepcopy(sbom)
    by_key = {
        _package_key(d["ecosystem"], d["name"], d["version"]): d["licenses"]
        for d in dependencies
        if d.get("licenses")
    }
    for component in enriched.get("components") or []:
        key = _purl_key(str(component.get("purl") or ""))
        licenses = by_key.get(key) if key else None
        if licenses and not component.get("licenses"):
            # "name" (not "id") keeps the document schema-valid for non-SPDX strings.
            component["licenses"] = [{"license": {"name": x}} for x in licenses]
            component.setdefault("properties", []).append(
                {"name": "codesentinel:license-source", "value": LICENSE_SOURCE}
            )
    tools = enriched.setdefault("metadata", {}).setdefault("tools", {})
    if isinstance(tools, dict):
        tools.setdefault("components", []).append(
            {"type": "application", "name": "CodeSentinel", "description": "license enrichment"}
        )
    return enriched


def canonical_sha256(document: dict[str, Any]) -> str:
    data = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(data.encode()).hexdigest()


def _upsert_vulnerabilities(db: Session, vulns: list[dict[str, Any]]) -> dict[str, Any]:
    unique = {v["osv_id"]: v for v in vulns}
    if not unique:
        return {}
    stmt = pg_insert(Vulnerability).values(
        [
            {
                "osv_id": v["osv_id"],
                "aliases": v["aliases"],
                "summary": v["summary"],
                "severity": v["severity"],
                "cvss_score": v["cvss_score"],
            }
            for v in unique.values()
        ]
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[Vulnerability.osv_id],
        set_={
            "aliases": stmt.excluded.aliases,
            "summary": stmt.excluded.summary,
            "severity": stmt.excluded.severity,
            "cvss_score": stmt.excluded.cvss_score,
        },
    )
    db.execute(stmt)
    rows = db.execute(
        select(Vulnerability.osv_id, Vulnerability.id).where(Vulnerability.osv_id.in_(unique))
    ).all()
    return {row[0]: row[1] for row in rows}


def persist(db: Session, job: ScanJob, results: list[AnalyzerResult]) -> dict[str, Any]:
    """Write dependencies, advisories and the SBOM in the caller's transaction."""
    dependencies = [d for r in results for d in r.artifacts.get("dependencies", [])][
        :MAX_DEPENDENCIES
    ]
    sbom = next((r.artifacts["sbom"] for r in results if "sbom" in r.artifacts), None)

    vuln_ids = _upsert_vulnerabilities(db, [v for d in dependencies for v in d["vulnerabilities"]])
    if dependencies:
        # One round trip; RETURNING rows come back in parameter order.
        dep_ids = db.scalars(
            insert(Dependency).returning(Dependency.id, sort_by_parameter_order=True),
            [
                {
                    "scan_job_id": job.id,
                    "ecosystem": dep["ecosystem"],
                    "name": dep["name"],
                    "version": dep["version"],
                    "purl": dep["purl"],
                    "is_direct": dep["is_direct"],
                    "is_pinned": dep["is_pinned"],
                    "scope": dep.get("scope", "unknown"),
                    "manifest_path": dep["manifest_path"],
                    "licenses": dep["licenses"],
                    "license_category": dep["license_category"],
                    "vulnerability_count": len(dep["vulnerabilities"]),
                    "recommended_version": dep.get("recommended_version"),
                }
                for dep in dependencies
            ],
        ).all()
        links = [
            {
                "dependency_id": dep_id,
                "vulnerability_id": vuln_ids[v["osv_id"]],
                "fixed_versions": v["fixed_versions"],
                "next_safe_version": v["next_safe_version"],
            }
            for dep_id, dep in zip(dep_ids, dependencies, strict=True)
            for v in {x["osv_id"]: x for x in dep["vulnerabilities"]}.values()
            if v["osv_id"] in vuln_ids
        ]
        if links:
            db.execute(insert(DependencyVulnerability), links)

    sbom_summary: dict[str, Any] | None = None
    if sbom is not None:
        document = enrich_sbom(sbom, dependencies)
        components = len(document.get("components") or [])
        db.add(
            SbomRecord(
                scan_job_id=job.id,
                format="cyclonedx-json",
                spec_version=str(document.get("specVersion", "")),
                component_count=components,
                sha256=canonical_sha256(document),
                content=document,
            )
        )
        sbom_summary = {"format": "cyclonedx-json", "components": components}

    return {
        "total": len(dependencies),
        "direct": sum(1 for d in dependencies if d["is_direct"] is True),
        "transitive": sum(1 for d in dependencies if d["is_direct"] is False),
        "unknown_relationship": sum(1 for d in dependencies if d["is_direct"] is None),
        "by_scope": dict(Counter(d.get("scope", "unknown") for d in dependencies)),
        "unpinned": sum(1 for d in dependencies if not d["is_pinned"]),
        "vulnerable": sum(1 for d in dependencies if d["vulnerabilities"]),
        "by_license_category": dict(Counter(d["license_category"] for d in dependencies)),
        "sbom": sbom_summary,
    }
