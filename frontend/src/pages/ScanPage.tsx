import { useParams, useSearchParams } from "react-router";

import { ApiError, API_BASE } from "../api/client";
import { ACTIVE, useScan } from "../api/hooks";
import { AiReviewView } from "../components/AiReviewView";
import { CoverageView } from "../components/CoverageView";
import { DependenciesView } from "../components/DependenciesView";
import { FindingsView } from "../components/FindingsView";
import { Tabs } from "../components/Tabs";
import { Verdict } from "../components/Verdict";
import { STATUS_LABEL, describeError, formatDate, shortSha } from "../lib/text";

export function ScanPage() {
  const { scanId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const scan = useScan(scanId);
  const tab = params.get("tab") ?? "findings";

  if (scan.isPending) return <p role="status" className="text-muted">Loading scan…</p>;
  if (scan.error instanceof ApiError && scan.error.status === 404) {
    return <p role="alert">This scan does not exist or belongs to another account.</p>;
  }
  if (scan.isError) return <p role="alert" className="text-fail">The scan could not be loaded.</p>;

  const s = scan.data;
  const running = ACTIVE.has(s.status);
  const finished = s.status === "completed" || s.status === "partial";
  const tabs = [
    { id: "findings", label: "Findings", count: s.coverage.findings?.total },
    { id: "dependencies", label: "Dependencies", count: s.coverage.dependencies?.total },
    ...(s.ai_review ? [{ id: "ai", label: "AI review" }] : []),
    { id: "coverage", label: "Coverage" },
  ];

  return (
    <article>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            <a href={s.repository.url} className="hover:underline" rel="noreferrer noopener" target="_blank">
              {s.repository.owner}/{s.repository.name}
            </a>
          </h1>
          <p className="mt-1 text-sm text-muted">
            {s.repository.default_branch} at <span className="font-mono text-ink">{shortSha(s.commit_sha)}</span>,
            scanned {formatDate(s.started_at ?? s.created_at)}
          </p>
        </div>
        {finished && (
          <div className="flex gap-2 text-sm">
            <a href={`${API_BASE}/scans/${s.id}/report`} download className="rounded border border-rule bg-panel px-3 py-1.5 hover:border-ink">
              Download JSON report
            </a>
            <a href={`${API_BASE}/scans/${s.id}/sarif`} download className="rounded border border-rule bg-panel px-3 py-1.5 hover:border-ink">
              Download SARIF
            </a>
            {s.coverage.dependencies?.sbom && (
              <a href={`${API_BASE}/scans/${s.id}/sbom`} download className="rounded border border-rule bg-panel px-3 py-1.5 hover:border-ink">
                Download SBOM
              </a>
            )}
          </div>
        )}
      </header>

      {running && (
        <section aria-live="polite" className="border-y border-ink py-6">
          <p className="text-lg font-medium">{STATUS_LABEL[s.status]}…</p>
          <progress max={100} value={s.progress} aria-label="Scan progress" className="mt-3 h-2 w-full max-w-md" />
          <p className="mt-2 text-sm text-muted">
            Downloading, unpacking and analyzing the repository. This page updates on its own.
          </p>
        </section>
      )}

      {s.status === "failed" && (
        <section role="alert" className="border-y border-fail py-6">
          <p className="text-lg font-medium text-fail">The scan failed</p>
          <p className="mt-1 text-sm">{describeError(s.error_code)}</p>
        </section>
      )}

      {finished && (
        <>
          <Verdict scan={s} />
          <div className="mt-8">
            <Tabs
              tabs={tabs}
              active={tabs.some((t) => t.id === tab) ? tab : "findings"}
              onChange={(id) => setParams({ tab: id }, { replace: true })}
            >
              {tab === "dependencies" ? (
                <DependenciesView scanId={s.id} />
              ) : tab === "ai" && s.ai_review ? (
                <AiReviewView scanId={s.id} />
              ) : tab === "coverage" ? (
                <CoverageView scan={s} />
              ) : (
                <FindingsView scanId={s.id} />
              )}
            </Tabs>
          </div>
        </>
      )}
    </article>
  );
}
