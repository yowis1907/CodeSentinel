"""OSV-Scanner adapter: known vulnerable dependencies and licenses (FR-AN-4, FR-AN-7).

Hardening (ADR-0011, ADR-0012):
- ``--config`` points at our empty config: the repository's osv-scanner.toml
  cannot ignore vulnerabilities or packages.
- ``--no-ignore``: the repository's .gitignore cannot hide lockfiles.
- ``--no-call-analysis=all``: call analysis may run build scripts (NFR-SEC-1).
Network use: package names and versions go to api.osv.dev and api.deps.dev.
"""

import tempfile
from pathlib import Path
from typing import Any

from packaging.version import InvalidVersion, Version

from app.analyzers.base import Analyzer, AnalyzerContext, AnalyzerOutputError, parse_json
from app.analyzers.licenses import CONCERN, categorize
from app.analyzers.manifests import classify, collect_manifests
from app.analyzers.models import (
    Category,
    Confidence,
    NormalizedFinding,
    Severity,
    normalize_path,
)
from app.analyzers.process import read_capped, run_tool

CONFIG_PATH = Path(__file__).parent / "config" / "osv-scanner.toml"
MAX_REPORT_BYTES = 64 * 1024 * 1024
TOOL = "osv-scanner"


def severity_from_score(score: str | None) -> Severity | None:
    try:
        value = float(score) if score else None
    except ValueError:
        return None
    if value is None:
        return None
    if value >= 9.0:
        return Severity.CRITICAL
    if value >= 7.0:
        return Severity.HIGH
    if value >= 4.0:
        return Severity.MEDIUM
    return Severity.LOW if value > 0 else Severity.INFO


def fixed_versions(vulns: list[dict[str, Any]], package: str) -> list[str]:
    """All ECOSYSTEM 'fixed' events for this package across the group's records."""
    found: set[str] = set()
    for vuln in vulns:
        for affected in vuln.get("affected") or []:
            name = str((affected.get("package") or {}).get("name", "")).lower()
            if name and name != package.lower():
                continue
            for rng in affected.get("ranges") or []:
                if rng.get("type") != "ECOSYSTEM":
                    continue
                found.update(str(e["fixed"]) for e in rng.get("events") or [] if "fixed" in e)
    return sorted(found, key=_version_key)


def _version_key(v: str) -> tuple[int, Version | str]:
    try:
        return (0, Version(v))
    except InvalidVersion:
        return (1, v)


def next_safe_version(current: str, fixed: list[str]) -> str | None:
    """Smallest fixed version above ``current``; None if not determinable."""
    try:
        cur = Version(current)
    except InvalidVersion:
        return None
    candidates = []
    for v in fixed:
        try:
            parsed = Version(v)
        except InvalidVersion:
            continue
        if parsed > cur:
            candidates.append(parsed)
    return str(min(candidates)) if candidates else None


class OsvScannerAnalyzer(Analyzer):
    name = TOOL
    executable = "osv-scanner"

    def analyze(self, ctx: AnalyzerContext) -> tuple[list[NormalizedFinding], int]:
        source = ctx.source.resolve()
        with tempfile.TemporaryDirectory(prefix="cs-osv-") as tmp:
            out = Path(tmp) / "report.json"
            argv = [
                self.tool_path(ctx),
                "scan",
                "source",
                "--recursive",
                "--no-ignore",
                "--config",
                str(CONFIG_PATH),
                "--no-call-analysis=all",
                # Without this, JSON lists only vulnerable packages and the inventory
                # would be incomplete (found in a real scan).
                "--all-packages",
                "--licenses",
                "--format",
                "json",
                "--output",
                str(out),
                "--verbosity",
                "error",
                str(source),
            ]
            result = run_tool(argv, cwd=Path(tmp), timeout_s=ctx.settings.analyzer_timeout_s)
            # 0: nothing found, 1: vulnerabilities found, 128: no packages found.
            if result.returncode == 128 or (result.returncode == 0 and not out.exists()):
                self.artifacts = {"dependencies": []}
                return [], 0
            if result.returncode not in (0, 1) or not out.exists():
                raise AnalyzerOutputError(f"osv-scanner exited with {result.returncode}")
            data = parse_json(read_capped(out, MAX_REPORT_BYTES))
        if not isinstance(data, dict):
            raise AnalyzerOutputError("unexpected osv-scanner output")
        return self._convert(data, source)

    def _convert(self, data: dict[str, Any], root: Path) -> tuple[list[NormalizedFinding], int]:
        manifests = collect_manifests(root)
        findings: list[NormalizedFinding] = []
        dependencies: list[dict[str, Any]] = []
        dropped = 0
        for res in data.get("results") or []:
            source_file = normalize_path(str((res.get("source") or {}).get("path", "")), str(root))
            if source_file is None:
                dropped += len(res.get("packages") or [])
                continue
            for pkg in res.get("packages") or []:
                dep, pkg_findings = self._package(pkg, source_file, manifests)
                dependencies.append(dep)
                findings.extend(pkg_findings)
        self.artifacts = {"dependencies": dependencies}
        return findings, dropped

    def _package(
        self, pkg: dict[str, Any], source_file: str, manifests: Any
    ) -> tuple[dict[str, Any], list[NormalizedFinding]]:
        info = pkg.get("package") or {}
        name, version = str(info.get("name", "")), str(info.get("version", ""))
        ecosystem = str(info.get("ecosystem", ""))
        facts = classify(manifests, source_file, name)
        licenses = [str(x) for x in pkg.get("licenses") or []][:10]
        category = categorize(licenses)
        vulns_by_id = {str(v.get("id")): v for v in pkg.get("vulnerabilities") or []}

        dep: dict[str, Any] = {
            "ecosystem": ecosystem,
            "name": name[:200],
            "version": version[:100] or None,
            "purl": f"pkg:{ecosystem.lower()}/{name}@{version}" if ecosystem and version else None,
            "is_direct": facts.is_direct,
            "is_pinned": facts.is_pinned,
            "manifest_path": source_file,
            "licenses": licenses,
            "license_category": category.value,
            "vulnerabilities": [],
        }
        findings: list[NormalizedFinding] = []
        for group in pkg.get("groups") or []:
            ids = [str(i) for i in group.get("ids") or []]
            records = [vulns_by_id[i] for i in ids if i in vulns_by_id]
            if not records:
                continue
            finding, vuln = self._vulnerability(
                name, version, facts.is_pinned, group, records, source_file
            )
            findings.append(finding)
            dep["vulnerabilities"].append(vuln)

        # One version that clears every known vulnerability with a recorded fix.
        safe_versions = [
            v["next_safe_version"] for v in dep["vulnerabilities"] if v["next_safe_version"]
        ]
        dep["recommended_version"] = max(safe_versions, key=_version_key) if safe_versions else None

        concern = CONCERN.get(category)
        if concern is not None:
            findings.append(
                self._license_finding(name, version, licenses, category.value, concern, source_file)
            )
        return dep, findings

    @staticmethod
    def _vulnerability(
        name: str,
        version: str,
        pinned: bool,
        group: dict[str, Any],
        records: list[dict[str, Any]],
        source_file: str,
    ) -> tuple[NormalizedFinding, dict[str, Any]]:
        ids = sorted({str(r.get("id")) for r in records})
        aliases = sorted({a for r in records for a in r.get("aliases") or []} | set(ids))
        primary = next((i for i in ids if i.startswith("GHSA-")), ids[0])
        summary = next((str(r["summary"]) for r in records if r.get("summary")), "")
        details = next((str(r["details"]) for r in records if r.get("details")), "")
        cwes = sorted(
            {c for r in records for c in (r.get("database_specific") or {}).get("cwe_ids") or []}
        )
        score = group.get("max_severity") or None
        severity = severity_from_score(score) or Severity.MEDIUM
        fixed = fixed_versions(records, name)
        safe = next_safe_version(version, fixed)

        if safe:
            remediation = (
                f"Upgrade {name} to {safe} or later "
                f"(first fixed version above {version} per OSV data)."
            )
        elif fixed:
            remediation = f"Upgrade {name} to a fixed version: {', '.join(fixed[:8])}."
        else:
            remediation = (
                f"No fixed version is recorded in OSV for {name}; "
                "consider an alternative or a mitigation."
            )
        description = (summary or details or "Known vulnerability")[:1500]
        if not pinned:
            description += (
                f"\n\nNote: {name} is not pinned to an exact version. OSV-Scanner assumed "
                f"version {version}; the version actually installed may differ."
            )
        finding = NormalizedFinding(
            category=Category.DEPENDENCY,
            tool=TOOL,
            rule_id=primary,
            severity=severity,
            confidence=Confidence.HIGH if pinned else Confidence.LOW,
            title=f"{name} {version}: {summary or primary}",
            description=description,
            file_path=source_file,
            evidence=f"{name}=={version}",
            cwe=cwes[0] if cwes else None,
            remediation=remediation,
            details={
                "package": name,
                "version": version,
                "aliases": aliases[:20],
                "cvss_score": score,
                "severity_from": "cvss" if severity_from_score(score) else "default",
                "fixed_versions": fixed[:20],
                "osv_url": f"https://osv.dev/vulnerability/{primary}",
            },
        )
        vuln = {
            "osv_id": primary,
            "aliases": aliases[:20],
            "summary": summary[:500],
            "severity": severity.value,
            "cvss_score": score,
            "fixed_versions": fixed[:20],
            "next_safe_version": safe,
        }
        return finding, vuln

    @staticmethod
    def _license_finding(
        name: str,
        version: str,
        licenses: list[str],
        category: str,
        concern: tuple[str, str],
        source_file: str,
    ) -> NormalizedFinding:
        severity, label = concern
        shown = ", ".join(licenses) if licenses else "none reported"
        return NormalizedFinding(
            category=Category.LICENSE,
            tool=TOOL,
            rule_id=f"license-{category}",
            severity=Severity(severity),
            confidence=Confidence.MEDIUM,
            title=f"{label}: {name} ({shown})",
            description=(
                f"{name} {version} is reported under: {shown}. This may impose obligations "
                "depending on how the software is distributed or offered. This is an "
                "automated classification, not legal advice."
            ),
            file_path=source_file,
            evidence=f"{name}=={version}",
            remediation="Review the license terms with whoever is responsible for compliance.",
            details={"package": name, "version": version, "licenses": licenses},
        )
