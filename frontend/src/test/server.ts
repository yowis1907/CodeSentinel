import { HttpResponse, http } from "msw";
import { setupServer } from "msw/node";

import type { Finding, FindingPage, Overview, Scan, User } from "../api/types";

export const API = "http://localhost:3000/api/v1";

export const user: User = { id: "u1", role: "user", email: "alice@example.com", created_at: "2026-11-24T10:00:00Z" };

export function scan(overrides: Partial<Scan> = {}): Scan {
  return {
    id: "s1",
    status: "completed",
    progress: 100,
    error_code: null,
    commit_sha: "7fd1a60b01f91b314f59955a4e4d4e80d8edf11d",
    ai_review: false,
    repository: { owner: "octo", name: "repo", default_branch: "main", url: "https://github.com/octo/repo" },
    risk: {
      overall: 21.7,
      security: 37.8,
      secrets: 0,
      dependencies: 30,
      quality: 6.4,
      assessment: "issues_detected",
      model_version: 1,
    },
    coverage: {
      findings: { total: 1, by_severity: { high: 1 }, by_category: { security: 1 } },
      analyzers: {
        bandit: { status: "ok", version: "1.9.4", findings: 1, duration_ms: 10, error: null, dropped: 0 },
      },
      inventory: { total_files: 3, analyzable_files: 1, languages: { Python: 1 }, project_types: ["python"], skipped: {} },
      risk: { model_version: 1, floors_applied: [], counted_findings: 1, excluded_findings: {} },
    },
    created_at: "2026-11-24T10:00:00Z",
    started_at: "2026-11-24T10:00:01Z",
    finished_at: "2026-11-24T10:00:30Z",
    ...overrides,
  };
}

export const finding: Finding = {
  id: "f1",
  tracked_issue_id: "t1",
  status: "open",
  category: "security",
  source: "scanner",
  tool: "bandit",
  rule_id: "B602",
  severity: "high",
  confidence: "high",
  title: "B602: subprocess_popen_with_shell_equals_true",
  description: "subprocess call with shell=True identified.",
  remediation: "Pass arguments as a list.",
  file_path: "app/core.py",
  line_start: 7,
  line_end: 7,
  evidence: "token = '[REDACTED]'",
  cwe: "CWE-78",
  details: { more_info: "https://bandit.readthedocs.io/x", rogue: "javascript:alert(1)" },
  created_at: "2026-11-24T10:00:30Z",
};

export function findingPage(items: Finding[] = [finding]): FindingPage {
  return {
    items,
    total: items.length,
    limit: 50,
    offset: 0,
    counts: { severity: { high: items.length }, category: { security: items.length } },
  };
}

export function overview(scans: [Scan, ...Scan[]] = [scan()]): Overview {
  const repository = scans[0].repository;
  return {
    scans: { total: 150, active: 0, by_status: { completed: 150 } },
    repositories_total: 22,
    repositories: [{
      ...repository, scan_count: scans.length, last_scanned_at: (scans.at(-1) ?? scans[0]).created_at,
      latest_scan: null,
      risk_history: scans.map((scan) => ({ scan_id: scan.id, created_at: scan.created_at, risk: scan.risk.overall ?? 0 })),
    }],
    exposure: { open_findings: 27, by_severity: { high: 27 }, by_category: { security: 27 }, repositories_considered: 22 },
  };
}

export const handlers = [
  http.get(`${API}/auth/me`, () => HttpResponse.json(user)),
  http.get(`${API}/notifications`, () => HttpResponse.json({ items: [], unread_count: 0 })),
  http.get(`${API}/overview`, () => HttpResponse.json(overview())),
  http.get(`${API}/scans`, () => HttpResponse.json({ items: [scan()], total: 1, limit: 20, offset: 0 })),
  http.get(`${API}/scans/:id`, () => HttpResponse.json(scan())),
  http.get(`${API}/scans/:id/findings`, () => HttpResponse.json(findingPage())),
  http.get(`${API}/scans/:id/findings/:findingId/history`, () => HttpResponse.json([])),
  http.get(`${API}/scans/:id/dependencies`, () =>
    HttpResponse.json({ items: [], total: 0, limit: 100, offset: 0, summary: { total: 0, vulnerable: 0, unpinned: 0, direct: 0 } }),
  ),
];

export const server = setupServer(...handlers);
