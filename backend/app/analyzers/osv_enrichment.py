"""Enrich sandbox coordinates with data read on the trusted worker."""

import json
import time
from contextlib import ExitStack
from functools import lru_cache
from typing import Any
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile

import httpx
from cvss import CVSS2, CVSS3, CVSS4, CVSSError  # type: ignore[import-untyped]
from packaging.utils import canonicalize_name

from app.analyzers.base import merge_duplicates
from app.analyzers.dependency_payload import DependencyPayload
from app.analyzers.isolated import clean_json, clean_text
from app.analyzers.licenses import CONCERN, categorize
from app.analyzers.models import AnalyzerResult, AnalyzerStatus, NormalizedFinding, Severity
from app.analyzers.osv import OsvScannerAnalyzer, next_safe_version
from app.analyzers.osv_database import Snapshot, read_advisory, read_snapshot

MAX_LICENSE_BYTES = 256 * 1024
LICENSE_ORIGIN = "https://api.deps.dev"
CVSS_CALCULATORS = {"CVSS_V2": CVSS2, "CVSS_V3": CVSS3, "CVSS_V4": CVSS4}
SEVERITY_LABELS = {severity.value.upper(): severity for severity in Severity}
SEVERITY_LABELS["MODERATE"] = Severity.MEDIUM


def lookup_licenses(
    client: httpx.Client, ecosystem: str, name: str, version: str
) -> tuple[str, ...]:
    path = "/v3/systems/{}/packages/{}/versions/{}".format(
        ecosystem.upper(), quote(name, safe=""), quote(version, safe="")
    )
    data = bytearray()
    with client.stream("GET", f"{LICENSE_ORIGIN}{path}") as response:
        if response.status_code == 404:
            return ()
        response.raise_for_status()
        for chunk in response.iter_bytes():
            data.extend(chunk)
            if len(data) > MAX_LICENSE_BYTES:
                raise ValueError("oversized deps.dev response")
    body = json.loads(data)
    licenses = body.get("licenses", []) if isinstance(body, dict) else None
    if not isinstance(licenses, list) or not all(isinstance(item, str) for item in licenses):
        raise ValueError("invalid deps.dev response")
    return tuple(clean_text(item)[:200] for item in licenses[:10])


def matching_advisory(record: dict[str, Any], dep: DependencyPayload) -> bool:
    normalize = canonicalize_name if dep.ecosystem == "PyPI" else str.lower
    return any(
        item.get("package", {}).get("ecosystem") == dep.ecosystem
        and normalize(item.get("package", {}).get("name", "")) == normalize(dep.name)
        for item in record.get("affected", [])
    )


def advisory_records(archive: ZipFile, dep: DependencyPayload) -> tuple[list[dict[str, Any]], bool]:
    records: list[dict[str, Any]] = []
    complete = True
    for advisory_id in dict.fromkeys(dep.vulnerability_ids):
        record = read_advisory(archive, advisory_id)
        if record is None or not matching_advisory(record, dep):
            complete = False
            continue
        records.append(record)
    return records, complete


def score_advisory(record: dict[str, Any]) -> str | None:
    scores = []
    for metric in record.get("severity") or []:
        calculator = CVSS_CALCULATORS.get(metric.get("type"))
        vector = metric.get("score")
        if calculator is not None and isinstance(vector, str) and len(vector) <= 512:
            try:
                scores.append(float(calculator(vector).scores()[0]))
            except CVSSError:
                continue
    return f"{max(scores):.1f}" if scores else None


def dependency_report(
    dep: DependencyPayload, records: list[dict[str, Any]], licenses: list[str]
) -> tuple[dict[str, Any], list[NormalizedFinding]]:
    category = categorize(licenses)
    reports = []
    findings = []
    for record in records:
        score = score_advisory(record)
        finding, report = OsvScannerAnalyzer._vulnerability(
            dep.name,
            dep.version or "",
            dep.ecosystem,
            dep.is_pinned,
            {"max_severity": score},
            [record],
            dep.manifest_path,
        )
        if score is None:
            label = (record.get("database_specific") or {}).get("severity", "")
            if isinstance(label, str) and (severity := SEVERITY_LABELS.get(label.upper())):
                finding.severity = severity
                report["severity"] = severity.value
                finding.details["severity_from"] = "advisory"
        finding.details["scope"] = dep.scope
        findings.append(finding)
        reports.append(clean_json(report))
    if concern := CONCERN.get(category):
        findings.append(
            OsvScannerAnalyzer._license_finding(
                dep.name,
                dep.version or "",
                licenses,
                category.value,
                concern,
                dep.manifest_path,
            )
        )
    fields = dep.model_dump(exclude={"vulnerability_ids"})
    return {
        **fields,
        "manifest_path": clean_text(dep.manifest_path),
        "licenses": licenses,
        "license_category": category.value,
        "vulnerabilities": reports,
        "purl": f"pkg:{dep.ecosystem.lower()}/{dep.name}@{dep.version}" if dep.version else None,
        "recommended_version": next_safe_version(
            dep.version or "", records, dep.name, dep.ecosystem
        ),
    }, findings


def enrich_dependencies(
    result: AnalyzerResult,
    client: httpx.Client,
    max_findings: int,
    snapshot: Snapshot | None,
) -> AnalyzerResult:
    packages: list[DependencyPayload] = result.artifacts.pop("dependencies", [])
    result.findings = []
    if snapshot is None or not snapshot.fresh:
        result.status, result.error = AnalyzerStatus.FAILED, "osv_database_unavailable"
        return result
    if result.status != AnalyzerStatus.OK:
        return result

    license_status = AnalyzerResult("deps.dev", AnalyzerStatus.OK)
    cached_licenses = lru_cache(maxsize=4096)(lookup_licenses)
    deadline = time.monotonic() + 10
    enriched = []
    findings = []
    try:
        with ExitStack() as stack:
            archives = {
                ecosystem: stack.enter_context(ZipFile(snapshot.archive(ecosystem)))
                for ecosystem in snapshot.ecosystems
            }
            for package in packages:
                if package.ecosystem not in archives:
                    result.status, result.error = AnalyzerStatus.FAILED, "osv_database_incomplete"
                    continue
                records, complete = advisory_records(archives[package.ecosystem], package)
                if not complete:
                    result.status, result.error = AnalyzerStatus.FAILED, "osv_advisory_unavailable"
                licenses = []
                if package.version:
                    try:
                        if time.monotonic() >= deadline:
                            raise ValueError("license lookup budget exhausted")
                        licenses = list(
                            cached_licenses(
                                client, package.ecosystem, package.name, package.version
                            )
                        )
                    except (httpx.HTTPError, ValueError):
                        license_status.status = AnalyzerStatus.FAILED
                        license_status.error = "license_lookup_unavailable"
                report, package_findings = dependency_report(package, records, licenses)
                enriched.append(report)
                findings.extend(package_findings)
    except (OSError, BadZipFile, ValueError, TypeError, AttributeError):
        result.status, result.error = AnalyzerStatus.FAILED, "osv_database_invalid"
    result.artifacts["dependencies"] = enriched
    findings = merge_duplicates(findings)
    result.dropped += max(0, len(findings) - max_findings)
    result.findings = findings[:max_findings]
    return license_status


def enrich_osv(results: list[AnalyzerResult], max_findings: int) -> str | None:
    result = next(item for item in results if item.name == "osv-scanner")
    snapshot = read_snapshot(verify_hashes=True)
    with httpx.Client(timeout=httpx.Timeout(2), trust_env=False) as client:
        status = enrich_dependencies(result, client, max_findings, snapshot)
    if status is not result:
        results.append(status)
    return snapshot.built_at.isoformat() if snapshot else None
