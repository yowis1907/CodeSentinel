import { useRowEntrance } from "../components/useRowEntrance";
import { ScanStatusBadge } from "../components/ScanStatusBadge";
import { type FormEvent, useId, useRef, useState } from "react";
import { ArrowDownUp, Crosshair, GitBranch, Plus, Search } from "lucide-react";
import { Retry, Skeleton, useConsole } from "../components/ConsoleUI";
import { Link, useNavigate, useSearchParams } from "react-router";

import { ApiError } from "../api/client";
import { ACTIVE, useCreateScan, useScans } from "../api/hooks";
import type { Scan } from "../api/types";
import { Pagination } from "../components/Pagination";
import { RiskNumber } from "../components/Verdict";
import { ASSESSMENT, STATUS_LABEL, describeError, formatDate, shortSha } from "../lib/text";

const GITHUB_URL = /^https:\/\/github\.com\/[A-Za-z0-9-]{1,39}\/[A-Za-z0-9._-]{1,100}(\.git)?\/?$/;

function NewScanForm() {
  const navigate = useNavigate();
  const { toast } = useConsole();
  const create = useCreateScan();
  const [url, setUrl] = useState("");
  const [commit, setCommit] = useState("");
  const [aiReview, setAiReview] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [commitError, setCommitError] = useState(false);
  const submitting = useRef(false);
  const ids = {
    url: useId(),
    urlErr: useId(),
    commit: useId(),
    commitHelp: useId(),
    ai: useId(),
    aiHelp: useId(),
  };

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    // Ref guard: two quick clicks must not start two scans.
    if (submitting.current) return;
    const value = url.trim();
    const sha = commit.trim().toLowerCase();
    if (!GITHUB_URL.test(value)) {
      setError(describeError("invalid_url"));
      return;
    }
    setError(null);
    if (sha && !/^[0-9a-f]{40}$/.test(sha)) {
      setCommitError(true);
      return;
    }
    setCommitError(false);
    submitting.current = true;
    try {
      const scan = await create.mutateAsync({
        repository_url: value,
        ai_review: aiReview,
        commit_sha: sha || undefined,
      });
      toast("Scan queued");
      navigate(`/scans/${scan.id}`);
    } catch (e) {
      setError(describeError(e instanceof ApiError ? e.code : null));
    } finally {
      submitting.current = false;
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate id="new-scan" className="card scroll-mt-6">
      <h2 className="mb-4 flex items-center gap-2 font-bold">
        <GitBranch size={18} className="text-accent" aria-hidden="true" /> New scan
      </h2>
      <label htmlFor={ids.url} className="block text-sm font-medium">
        Public GitHub repository
      </label>
      <div className="mt-1 flex flex-col gap-3 sm:flex-row">
        <input
          id={ids.url}
          type="url"
          inputMode="url"
          spellCheck={false}
          placeholder="https://github.com/owner/repository"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? ids.urlErr : undefined}
          className="min-w-0 flex-1 rounded border border-rule bg-panel px-3 py-2 font-mono text-sm aria-[invalid=true]:border-fail"
        />
        <button type="submit" disabled={create.isPending} className="cta disabled:opacity-60">
          <Plus size={16} aria-hidden="true" /> {create.isPending ? "Starting…" : "Start scan"}
        </button>
      </div>
      {error && (
        <p id={ids.urlErr} role="alert" className="mt-2 text-sm text-fail">
          {error}
        </p>
      )}
      <details className="mt-4 text-sm">
        <summary className="cursor-pointer font-medium">Scan a specific commit</summary>
        <label htmlFor={ids.commit} className="mt-2 block">
          Commit SHA
        </label>
        <input
          id={ids.commit}
          value={commit}
          onChange={(event) => {
            setCommit(event.target.value);
            setCommitError(false);
          }}
          spellCheck={false}
          aria-describedby={ids.commitHelp}
          aria-invalid={commitError}
          className="mt-1 w-full max-w-md rounded border border-rule bg-panel px-3 py-2 font-mono"
        />
        <p
          id={ids.commitHelp}
          role={commitError ? "alert" : undefined}
          className={commitError ? "text-fail" : "text-muted"}
        >
          {commitError
            ? "Enter a full 40-character hexadecimal SHA."
            : "Leave blank to scan the default branch."}
        </p>
      </details>
      <div className="mt-4 flex items-start gap-2">
        <input
          id={ids.ai}
          type="checkbox"
          checked={aiReview}
          onChange={(e) => setAiReview(e.target.checked)}
          aria-describedby={ids.aiHelp}
          className="mt-1 size-4"
        />
        <div>
          <label htmlFor={ids.ai} className="text-sm font-medium">
            Add an AI review
          </label>
          <p id={ids.aiHelp} className="text-sm text-muted">
            Sends short, redacted excerpts of flagged code (never secrets) to Anthropic for explanations.
            Suggestions are not verified and do not affect the risk score.
          </p>
        </div>
      </div>
    </form>
  );
}

function StatusCell({ scan }: { scan: Scan }) {
  if (ACTIVE.has(scan.status)) {
    return (
      <div className="flex items-center gap-2">
        <progress
          max={100}
          value={scan.progress}
          aria-label={`Scan progress for ${scan.repository.owner}/${scan.repository.name}`}
          className="h-1.5 w-20"
        />
        <ScanStatusBadge status={scan.status} />
      </div>
    );
  }
  return <ScanStatusBadge status={scan.status} />;
}

export function ScansPage() {
  const [offset, setOffset] = useState(0);
  const scans = useScans(offset);
  const [params, setParams] = useSearchParams();
  const search = params.get("q") ?? "";
  const status = params.get("status") ?? "";
  const sort = params.get("sort") ?? "latest";
  const rowEntrance = useRowEntrance(JSON.stringify([search, status, sort, offset]), Boolean(scans.data?.total));
  const items = (scans.data?.items ?? []).filter(
    (scan) =>
      (!status || (status === "active" ? ACTIVE.has(scan.status) : scan.status === status)) &&
      (scan.repository.owner + "/" + scan.repository.name)
        .toLowerCase()
        .includes(search.trim().toLowerCase()),
  );
  items.sort((a, b) =>
    sort === "risk"
      ? (b.risk.overall ?? -1) - (a.risk.overall ?? -1)
      : sort === "oldest"
        ? a.created_at.localeCompare(b.created_at)
        : b.created_at.localeCompare(a.created_at),
  );
  function change(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
    setOffset(0);
  }

  return (
    <div>
      <h1 className="page-title">Scans</h1>
      <p className="mb-6 mt-2 text-sm text-muted">Start a repository scan and compare your results.</p>
      <NewScanForm />

      <section aria-labelledby="history" className="card mt-6">
        <h2 id="history" className="mb-3 flex items-center gap-2 font-bold">
          <Crosshair size={18} aria-hidden="true" />
          Scan history
        </h2>
        <div className="mb-4 flex flex-wrap gap-2">
          <label className="control min-w-0 flex-1 justify-start">
            <Search size={16} aria-hidden="true" />
            <input
              type="search"
              aria-label="Filter scan history"
              placeholder="Search repositories"
              value={search}
              onChange={(e) => change("q", e.target.value)}
              className="min-w-0 flex-1"
            />
          </label>
          <select
            aria-label="Scan status"
            value={status}
            onChange={(e) => change("status", e.target.value)}
            className="control"
          >
            <option value="">All statuses</option>
            <option value="active">Active scans</option>
            {Object.entries(STATUS_LABEL).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <label className="control">
            <ArrowDownUp size={16} aria-hidden="true" />
            <select aria-label="Sort scans" value={sort} onChange={(e) => change("sort", e.target.value)}>
              <option value="latest">Newest</option>
              <option value="oldest">Oldest</option>
              <option value="risk">Highest risk</option>
            </select>
          </label>
        </div>
        {(search || status || sort !== "latest") && (
          <p className="mb-3 text-xs text-muted">Search, filters and sorting apply to the current page.</p>
        )}
        {scans.isPending && <Skeleton label="Loading scans…" />}
        {scans.isError && <Retry retry={() => void scans.refetch()}>Scans could not be loaded.</Retry>}
        {scans.data && scans.data.total === 0 && (
          <p className="text-muted">No scans yet. Paste a repository URL above to run the first one.</p>
        )}
        {scans.data && scans.data.total > 0 && (
          <>
            <div className="data-wrap">
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">Your scans, newest first</caption>
                <thead className="border-b border-ink text-muted">
                  <tr>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Repository
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Commit
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Status
                    </th>
                    <th scope="col" className="py-2 pr-4 text-right font-medium">
                      Risk
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Duration
                    </th>
                    <th scope="col" className="py-2 font-medium">
                      Started
                    </th>
                  </tr>
                </thead>
                <tbody ref={rowEntrance}>
                  {items.map((scan) => (
                    <tr key={scan.id} className="border-b border-rule">
                      <td className="py-3 pr-4">
                        <Link to={`/scans/${scan.id}`} className="font-medium text-accent hover:underline">
                          {scan.repository.owner}/{scan.repository.name}
                        </Link>
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs">{shortSha(scan.commit_sha)}</td>
                      <td className="py-3 pr-4">
                        <StatusCell scan={scan} />
                      </td>
                      <td className="py-3 pr-4 text-right">
                        <RiskNumber value={scan.risk.overall} />
                        {scan.risk.overall !== null && (
                          <meter
                            aria-label="Risk score"
                            className="meter mt-1"
                            min={0}
                            max={100}
                            value={scan.risk.overall}
                          />
                        )}
                        {scan.risk.assessment && (
                          <span className="mt-1 block text-xs text-muted">
                            {ASSESSMENT[scan.risk.assessment].headline}
                          </span>
                        )}
                      </td>
                      <td className="py-3 pr-4 text-muted">
                        {scan.finished_at && scan.started_at
                          ? Math.max(
                              0,
                              Math.round(
                                (Date.parse(scan.finished_at) - Date.parse(scan.started_at)) / 1000,
                              ),
                            ) + " s"
                          : "—"}
                      </td>
                      <td className="py-3 text-muted">{formatDate(scan.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!items.length && <p className="py-4 text-sm text-muted">No matches on this page.</p>}
            <Pagination
              total={scans.data.total}
              limit={scans.data.limit}
              offset={offset}
              onChange={setOffset}
            />
          </>
        )}
      </section>
    </div>
  );
}
