import { CircleCheck, CircleMinus, CircleX, Clock } from "lucide-react";
import type { Scan } from "../api/types";

const ANALYZER_PURPOSE: Record<string, string> = {
  bandit: "Python security patterns",
  gitleaks: "Hardcoded secrets",
  ruff: "Python code quality",
  "osv-scanner": "Known vulnerable dependencies",
  "deps.dev": "Dependency licenses",
  syft: "Software bill of materials",
};

const STATUS_TEXT: Record<string, { text: string; tone: string }> = {
  ok: { text: "Ran", tone: "text-ok" },
  skipped: { text: "Not applicable", tone: "text-muted" },
  failed: { text: "Failed", tone: "text-fail" },
  timeout: { text: "Timed out", tone: "text-fail" },
};

const SKIP_REASON: Record<string, string> = {
  no_python_files: "no Python files",
  tool_not_installed: "tool not installed",
  invalid_output: "unreadable output",
  output_too_large: "output too large",
  timeout: "time limit reached",
  osv_database_unavailable: "OSV database missing or stale",
  license_lookup_unavailable: "Some licenses could not be checked",
};

export function CoverageView({ scan }: { scan: Scan }) {
  const inv = scan.coverage.inventory;
  const analyzers = Object.entries(scan.coverage.analyzers ?? {});
  const skipped = { ...(scan.coverage.extraction?.skipped ?? {}), ...(inv?.skipped ?? {}) };
  const excluded = scan.coverage.risk?.excluded_findings ?? {};

  const icons = { ok: CircleCheck, skipped: CircleMinus, failed: CircleX, timeout: Clock };
  const languages = Object.entries(inv?.languages ?? {});
  const maxFiles = Math.max(1, ...languages.map(([, n]) => n));

  return (
    <div className="panels">
      <section className="card">
        <h3 className="font-medium">What ran</h3>
        <div className="mt-3 grid gap-2">
          {analyzers.map(([name, a]) => {
            const status = STATUS_TEXT[a.status] ?? { text: a.status, tone: "" };
            const Icon = icons[a.status] ?? CircleMinus;
            return (
              <article key={name} className="motion-in rounded-lg bg-sheet p-3 text-sm">
                <div>
                  {name} <span className="font-mono text-xs text-muted">{a.version}</span>
                  <p className="text-xs text-muted">{ANALYZER_PURPOSE[name]}</p>
                </div>
                <div className={`mt-2 flex flex-wrap items-center gap-2 ${status.tone}`}>
                  <Icon size={16} aria-hidden="true" />
                  {status.text}
                  {a.error && <p className="text-xs text-muted">{SKIP_REASON[a.error] ?? a.error}</p>}
                </div>
                {name === "osv-scanner" && scan.coverage.osv_database_built_at && (
                  <p className="mt-1 text-xs text-muted">
                    Database updated{" "}
                    <time dateTime={scan.coverage.osv_database_built_at}>
                      {scan.coverage.osv_database_built_at.slice(0, 10)} UTC
                    </time>
                  </p>
                )}
                {name !== "deps.dev" && (
                  <div className="mt-1 text-xs text-muted">{a.findings} findings</div>
                )}
              </article>
            );
          })}
        </div>
      </section>

      <section className="card">
        <h3 className="font-medium">What was read</h3>
        {inv && (
          <dl className="mt-2 grid grid-cols-[1fr_auto] gap-y-1 text-sm">
            <dt className="text-muted">Files in repository</dt>
            <dd className="tabular-nums">{inv.total_files}</dd>
            <dt className="text-muted">Python files analyzed</dt>
            <dd className="tabular-nums">{inv.analyzable_files}</dd>
            {Object.entries(skipped).map(([reason, n]) => (
              <div key={reason} className="contents">
                <dt className="text-muted">Skipped: {reason.replaceAll("_", " ")}</dt>
                <dd className="tabular-nums">{n}</dd>
              </div>
            ))}
          </dl>
        )}
        {inv && Object.keys(inv.languages).length > 0 && (
          <div className="mt-5 grid gap-2 text-sm">
            <h3 className="font-bold">Language distribution</h3>
            {languages.map(([language, count]) => (
              <div key={language} className="grid grid-cols-[minmax(0,1fr)_1fr_32px] items-center gap-2">
                <span className="break-words">{language}</span>
                <meter
                  className="meter bar-fill"
                  min={0}
                  max={maxFiles}
                  value={count}
                  aria-label={language}
                />
                <span>{count}</span>
              </div>
            ))}
          </div>
        )}
        {Object.keys(excluded).length > 0 && (
          <>
            <h3 className="mt-6 font-medium">Not counted in the risk score</h3>
            <ul className="mt-1 text-sm text-muted">
              {Object.entries(excluded).map(([reason, n]) => (
                <li key={reason}>
                  {n} {reason.replace("category_", "").replace("status_", "marked ").replaceAll("_", " ")}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}
