// Mirrors docs/API_SPECIFICATION.md. Keep in sync with backend schemas.

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Category = "security" | "secret" | "dependency" | "quality" | "license";
export type ScanStatus = "queued" | "running" | "completed" | "partial" | "failed" | "cancelled";
export type Assessment =
  | "issues_detected"
  | "no_issues_detected"
  | "no_issues_in_analyzed_files"
  | "analysis_incomplete";

export interface User {
  role: "user" | "admin";
  id: string;
  email: string;
  created_at: string;
}

export interface AnalyzerCoverage {
  status: "ok" | "failed" | "timeout" | "skipped";
  version: string | null;
  findings: number;
  duration_ms: number;
  error: string | null;
  dropped: number;
}

export interface Coverage {
  osv_database_built_at?: string | null;
  inventory?: {
    total_files: number;
    analyzable_files: number;
    languages: Record<string, number>;
    project_types: string[];
    skipped: Record<string, number>;
  };
  extraction?: { files: number; skipped: Record<string, number> };
  analyzers?: Record<string, AnalyzerCoverage>;
  incomplete_analyzers?: string[];
  findings?: {
    total: number;
    by_severity: Partial<Record<Severity, number>>;
    by_category: Partial<Record<Category, number>>;
  };
  dependencies?: {
    total: number;
    direct: number;
    transitive: number;
    vulnerable: number;
    by_scope?: Record<string, number>;
    sbom: { format: string; components: number } | null;
  };
  risk?: {
    model_version: number;
    floors_applied: string[];
    counted_findings: number;
    excluded_findings: Record<string, number>;
  };
  ai_review?: { status: string; error: string | null; findings_sent: number };
}

export interface Risk {
  overall: number | null;
  security: number | null;
  secrets: number | null;
  dependencies: number | null;
  quality: number | null;
  assessment: Assessment | null;
  model_version: number | null;
}

export interface Scan {
  id: string;
  status: ScanStatus;
  progress: number;
  error_code: string | null;
  commit_sha: string;
  ai_review: boolean;
  repository: { owner: string; name: string; default_branch: string; url: string };
  risk: Risk;
  coverage: Coverage;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Finding {
  id: string;
  tracked_issue_id: string;
  status: string;
  category: Category;
  source: "scanner" | "ai";
  tool: string;
  rule_id: string;
  severity: Severity;
  confidence: "high" | "medium" | "low";
  title: string;
  description: string;
  remediation: string;
  file_path: string;
  line_start: number | null;
  line_end: number | null;
  evidence: string;
  cwe: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface FindingStatusHistoryEntry {
  id: string;
  old_status: string;
  new_status: string;
  reason: string;
  created_at: string;
}

export interface FindingPage extends Page<Finding> {
  counts: { severity: Partial<Record<Severity, number>>; category: Partial<Record<Category, number>> };
}

export interface DependencyVulnerability {
  osv_id: string;
  aliases: string[];
  summary: string;
  severity: Severity;
  cvss_score: string | null;
  fixed_versions: string[];
  next_safe_version: string | null;
}

export interface Dependency {
  id: string;
  ecosystem: string;
  name: string;
  version: string | null;
  is_direct: boolean | null;
  is_pinned: boolean;
  scope: "runtime" | "development" | "unknown";
  manifest_path: string;
  licenses: string[];
  license_category: string;
  recommended_version: string | null;
  vulnerabilities: DependencyVulnerability[];
}

export interface AiReview {
  label: string;
  status: string;
  error: string | null;
  model: string | null;
  summary: string;
  reviews: {
    finding_id: string;
    explanation: string;
    false_positive_likelihood: "low" | "medium" | "high";
    suggested_fix: string;
  }[];
  findings_sent: number;
  dropped: number;
}

export type ScanSort = "newest" | "oldest" | "risk_desc" | "risk_asc";
export type FindingSort = "severity" | "file" | "rule" | "tool" | "title";
export type FindingGroupBy = "file" | "rule" | "tool" | "category";

export interface FindingGroups {
  by: FindingGroupBy;
  total: number;
  items: { key: string; count: number; max_severity: Severity }[];
}

export interface DependencyPage extends Page<Dependency> {
  summary: { total: number; vulnerable: number; unpinned: number; direct: number };
}

export interface Overview {
  scans: { total: number; active: number; by_status: Partial<Record<ScanStatus, number>> };
  repositories_total: number;
  repositories: {
    owner: string;
    name: string;
    url: string;
    scan_count: number;
    last_scanned_at: string;
    latest_scan: {
      id: string; status: ScanStatus; created_at: string; finished_at: string | null;
      risk: number | null; assessment: Assessment | null;
    } | null;
    risk_history: { scan_id: string; created_at: string; risk: number }[];
  }[];
  exposure: {
    open_findings: number;
    by_severity: Partial<Record<Severity, number>>;
    by_category: Partial<Record<Category, number>>;
    repositories_considered: number;
  };
}
