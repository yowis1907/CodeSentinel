import { type FormEvent, useId, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";

import { ApiError } from "../api/client";
import { ACTIVE, useCreateScan, useScans } from "../api/hooks";
import type { Scan } from "../api/types";
import { Pagination } from "../components/Pagination";
import { RiskNumber } from "../components/Verdict";
import { ASSESSMENT, STATUS_LABEL, describeError, formatDate, shortSha } from "../lib/text";

const GITHUB_URL = /^https:\/\/github\.com\/[A-Za-z0-9-]{1,39}\/[A-Za-z0-9._-]{1,100}(\.git)?\/?$/;

function NewScanForm() {
  const navigate = useNavigate();
  const create = useCreateScan();
  const [url, setUrl] = useState("");
  const [aiReview, setAiReview] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submitting = useRef(false);
  const ids = { url: useId(), urlErr: useId(), ai: useId(), aiHelp: useId() };

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    // Ref guard: two quick clicks must not start two scans.
    if (submitting.current) return;
    const value = url.trim();
    if (!GITHUB_URL.test(value)) {
      setError(describeError("invalid_url"));
      return;
    }
    setError(null);
    submitting.current = true;
    try {
      const scan = await create.mutateAsync({ repository_url: value, ai_review: aiReview });
      navigate(`/scans/${scan.id}`);
    } catch (e) {
      setError(describeError(e instanceof ApiError ? e.code : null));
    } finally {
      submitting.current = false;
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate className="border-b border-rule pb-8">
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
        <button
          type="submit"
          disabled={create.isPending}
          className="rounded bg-accent px-5 py-2 font-medium text-white hover:bg-accent-strong disabled:opacity-60"
        >
          {create.isPending ? "Starting…" : "Start scan"}
        </button>
      </div>
      {error && (
        <p id={ids.urlErr} role="alert" className="mt-2 text-sm text-fail">
          {error}
        </p>
      )}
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
            Sends short, redacted excerpts of flagged code (never secrets) to Anthropic for
            explanations. Suggestions are not verified and do not affect the risk score.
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
        <span className="text-muted">{STATUS_LABEL[scan.status]}</span>
      </div>
    );
  }
  const tone = scan.status === "failed" ? "text-fail" : scan.status === "partial" ? "text-warn" : "";
  return <span className={tone}>{STATUS_LABEL[scan.status] ?? scan.status}</span>;
}

export function ScansPage() {
  const [offset, setOffset] = useState(0);
  const scans = useScans(offset);

  return (
    <div>
      <h1 className="mb-6 text-2xl font-semibold tracking-tight">Scans</h1>
      <NewScanForm />

      <section aria-labelledby="history" className="mt-8">
        <h2 id="history" className="sr-only">
          Scan history
        </h2>
        {scans.isPending && <p role="status" className="text-muted">Loading scans…</p>}
        {scans.isError && <p role="alert" className="text-fail">Scans could not be loaded.</p>}
        {scans.data && scans.data.total === 0 && (
          <p className="text-muted">No scans yet. Paste a repository URL above to run the first one.</p>
        )}
        {scans.data && scans.data.total > 0 && (
          <>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">Your scans, newest first</caption>
                <thead className="border-b border-ink text-muted">
                  <tr>
                    <th scope="col" className="py-2 pr-4 font-medium">Repository</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Commit</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Status</th>
                    <th scope="col" className="py-2 pr-4 text-right font-medium">Risk</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Result</th>
                    <th scope="col" className="py-2 font-medium">Started</th>
                  </tr>
                </thead>
                <tbody>
                  {scans.data.items.map((scan) => (
                    <tr key={scan.id} className="border-b border-rule">
                      <td className="py-3 pr-4">
                        <Link to={`/scans/${scan.id}`} className="font-medium text-accent hover:underline">
                          {scan.repository.owner}/{scan.repository.name}
                        </Link>
                      </td>
                      <td className="py-3 pr-4 font-mono text-xs">{shortSha(scan.commit_sha)}</td>
                      <td className="py-3 pr-4"><StatusCell scan={scan} /></td>
                      <td className="py-3 pr-4 text-right"><RiskNumber value={scan.risk.overall} /></td>
                      <td className="py-3 pr-4 text-muted">
                        {scan.risk.assessment ? ASSESSMENT[scan.risk.assessment].headline : ""}
                      </td>
                      <td className="py-3 text-muted">{formatDate(scan.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination total={scans.data.total} limit={scans.data.limit} offset={offset} onChange={setOffset} />
          </>
        )}
      </section>
    </div>
  );
}
