import uuid

from pydantic import BaseModel

from app.models.dependency import Dependency, DependencyVulnerability, Vulnerability


class DependencyVulnerabilityOut(BaseModel):
    osv_id: str
    aliases: list[str]
    summary: str
    severity: str
    cvss_score: str | None
    fixed_versions: list[str]
    next_safe_version: str | None


class DependencyOut(BaseModel):
    id: uuid.UUID
    ecosystem: str
    name: str
    version: str | None
    purl: str | None
    is_direct: bool | None
    is_pinned: bool
    scope: str
    manifest_path: str
    licenses: list[str]
    license_category: str
    recommended_version: str | None
    vulnerabilities: list[DependencyVulnerabilityOut]

    @classmethod
    def build(
        cls, dep: Dependency, vulns: list[tuple[Vulnerability, DependencyVulnerability]]
    ) -> "DependencyOut":
        return cls(
            id=dep.id,
            ecosystem=dep.ecosystem,
            name=dep.name,
            version=dep.version,
            purl=dep.purl,
            is_direct=dep.is_direct,
            is_pinned=dep.is_pinned,
            scope=dep.scope,
            manifest_path=dep.manifest_path,
            licenses=dep.licenses,
            license_category=dep.license_category,
            recommended_version=dep.recommended_version,
            vulnerabilities=[
                DependencyVulnerabilityOut(
                    osv_id=v.osv_id,
                    aliases=v.aliases,
                    summary=v.summary,
                    severity=v.severity,
                    cvss_score=v.cvss_score,
                    fixed_versions=link.fixed_versions,
                    next_safe_version=link.next_safe_version,
                )
                for v, link in vulns
            ],
        )


class DependencySummaryOut(BaseModel):
    """Totals for the whole scan, independent of filters."""

    total: int
    vulnerable: int
    unpinned: int
    direct: int


class DependencyPage(BaseModel):
    items: list[DependencyOut]
    summary: DependencySummaryOut
    total: int
    limit: int
    offset: int
