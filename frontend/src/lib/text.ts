// Plain-language copy for codes the API returns. One place, one vocabulary.

import type { Assessment, Severity } from "../api/types";

export const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];

export const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Info",
};

export const CATEGORY_LABEL: Record<string, string> = {
  security: "Security",
  secret: "Secrets",
  dependency: "Dependencies",
  quality: "Code quality",
  license: "Licenses",
};

export const ASSESSMENT: Record<Assessment, { headline: string; caveat: string }> = {
  issues_detected: {
    headline: "Issues found",
    caveat: "The scanners reported the findings below. Not every finding is exploitable.",
  },
  no_issues_detected: {
    headline: "No issues reported",
    caveat:
      "The scanners found nothing to report. Static analysis has blind spots, so this is not proof that the code is secure.",
  },
  no_issues_in_analyzed_files: {
    headline: "No issues in the files that were analyzed",
    caveat:
      "Some code was not analyzed (an unsupported language, skipped files, or an analyzer that did not apply). See coverage.",
  },
  analysis_incomplete: {
    headline: "Analysis incomplete",
    caveat:
      "At least one analyzer failed or timed out. The risk score is a lower bound until the scan is repeated.",
  },
};

export const STATUS_LABEL: Record<string, string> = {
  queued: "Queued",
  running: "Scanning",
  completed: "Completed",
  partial: "Completed with gaps",
  failed: "Failed",
  cancelled: "Cancelled",
};

const ERRORS: Record<string, string> = {
  invalid_url: "Enter a GitHub repository URL like https://github.com/owner/name.",
  repository_not_found: "That repository does not exist or is not public.",
  commit_not_reachable: "That commit must be on the default branch or at a branch tip in this repository.",
  repository_not_public: "Only public repositories can be scanned.",
  repository_too_large: "That repository is larger than the scan limit.",
  scan_already_active: "This commit is already being scanned.",
  too_many_active_scans: "You already have the maximum number of scans running. Wait for one to finish.",
  upstream_unavailable: "GitHub or the job queue is unavailable right now. Try again in a minute.",
  ai_review_unavailable: "AI review is not configured on this server. Start the scan without it.",
  "Invalid email or password": "The email or password is incorrect.",
  account_pending: "Your account is awaiting admin approval.",
  account_rejected: "Your access request was rejected.",
  registration_already_decided: "This request has already been reviewed.",
  "Email is already registered": "An account with this email already exists. Sign in instead.",
  "Too many requests": "Too many attempts. Wait a moment and try again.",
  validation_error: "Check the highlighted fields.",
  "CSRF check failed": "The page's security token is missing or outdated. Reload the page and try again.",
  "Not authenticated": "Your session ended. Sign in again to continue.",
  "Service unavailable": "The service is temporarily unavailable. Try again in a minute.",
  // Worker error codes
  unsafe_archive_path: "The repository archive contained unsafe paths and was rejected.",
  too_many_files: "The repository has more files than the scan limit.",
  too_large: "The repository is larger than the scan limit once extracted.",
  corrupt_archive: "The repository archive could not be read.",
  download_too_large: "The repository download exceeded the size limit.",
  timeout: "The scan took longer than the time limit.",
  worker_lost: "The scan worker stopped unexpectedly.",
  queue_timeout: "The scan waited too long in the queue.",
  queue_unavailable: "The job queue was unavailable.",
  analyzer_failed: "At least one analyzer failed; results are partial.",
  internal_error: "The scan failed because of an internal error.",
};

export function describeError(code: string | null | undefined): string {
  if (!code) return "Something went wrong. Try again.";
  return ERRORS[code] ?? `The request failed (${code}).`;
}

export function shortSha(sha: string): string {
  return sha.slice(0, 7);
}

export function formatDate(iso: string | null): string {
  if (!iso) return "";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(iso),
  );
}
