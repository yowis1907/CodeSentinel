import { ScanStatusBadge } from "../components/ScanStatusBadge";
import { Download, GitCommitHorizontal } from "lucide-react";
import { Retry, Skeleton } from "../components/ConsoleUI";
import { useParams, useSearchParams } from "react-router";

import { ApiError, scanExportUrl } from "../api/client";
import { ACTIVE, useScan } from "../api/hooks";
import { AiReviewView } from "../components/AiReviewView";
import { CoverageView } from "../components/CoverageView";
import { DependenciesView } from "../components/DependenciesView";
import { FindingsView } from "../components/FindingsView";
import { Tabs } from "../components/Tabs";
import { Verdict } from "../components/Verdict";
import { describeError, formatDate, shortSha } from "../lib/text";

export function ScanPage() {
  const { scanId = "" } = useParams();
  const [params, setParams] = useSearchParams();
  const scan = useScan(scanId);
  const tab = params.get("tab") ?? "findings";

  if (scan.isPending) return <Skeleton label="Loading scan…" />;
  if (scan.error instanceof ApiError && scan.error.status === 404) {
    return <p role="alert">This scan does not exist or belongs to another account.</p>;
  }
  if (scan.isError) return <Retry retry={() => void scan.refetch()}>The scan could not be loaded.</Retry>;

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
    <article className="grid gap-4">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title flex items-center gap-2">
            <GitCommitHorizontal size={26} aria-hidden="true" />
            <a
              href={s.repository.url.startsWith("https://") ? s.repository.url : undefined}
              className="hover:underline"
              rel="noreferrer noopener"
              target="_blank"
            >
              {s.repository.owner}/{s.repository.name}
            </a>
          </h1>
          <p className="mt-1 text-sm text-muted">
            {s.repository.default_branch} at{" "}
            <span className="font-mono text-ink">{shortSha(s.commit_sha)}</span>, scanned{" "}
            {formatDate(s.started_at ?? s.created_at)}
          </p>
        </div>
        {finished && (
          <details className="relative text-sm">
            <summary className="control list-none">
              <Download size={16} aria-hidden="true" /> Downloads
            </summary>
            <div className="download-links card absolute right-0 z-10 grid w-52 gap-2">
              <a
                href={scanExportUrl(s.id, "report")}
                download
                className="rounded border border-rule bg-panel px-3 py-1.5 hover:border-ink"
              >
                Download JSON report
              </a>
              <a
                href={scanExportUrl(s.id, "sarif")}
                download
                className="rounded border border-rule bg-panel px-3 py-1.5 hover:border-ink"
              >
                Download SARIF
              </a>
              {s.coverage.dependencies?.sbom && (
                <a
                  href={scanExportUrl(s.id, "sbom")}
                  download
                  className="rounded border border-rule bg-panel px-3 py-1.5 hover:border-ink"
                >
                  Download SBOM
                </a>
              )}
            </div>
          </details>
        )}
      </header>

      {!running && <ScanStatusBadge status={s.status} />}
      {running && (
        <section aria-live="polite" className="card">
          <ScanStatusBadge status={s.status} />
          <progress
            max={100}
            value={s.progress}
            aria-label="Scan progress"
            className="mt-3 h-2 w-full max-w-md"
          />
          <p className="mt-2 font-mono text-sm">{s.progress}%</p>
          <ol className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {["Queued", "Downloading", "Analyzing", "Finalizing"].map((label, i) => {
              const step = s.status === "queued" ? 0 : s.progress < 60 ? 1 : s.progress < 95 ? 2 : 3;
              return (
                <li
                  key={label}
                  aria-current={step === i ? "step" : undefined}
                  className={step === i ? "control bg-accent-soft" : "control text-muted"}
                >
                  {i + 1}. {label}
                </li>
              );
            })}
          </ol>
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
              onChange={(id) =>
                setParams(
                  (current) => {
                    const next = new URLSearchParams(current);
                    next.set("tab", id);
                    return next;
                  },
                  { replace: true },
                )
              }
            >
              {tab === "dependencies" ? (
                <DependenciesView scanId={s.id} summary={s.coverage.dependencies} />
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
