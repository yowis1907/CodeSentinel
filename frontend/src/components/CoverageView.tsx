import type { Scan } from "../api/types";

const ANALYZER_PURPOSE: Record<string, string> = {
  bandit: "Python security patterns",
  gitleaks: "Hardcoded secrets",
  ruff: "Python code quality",
  "osv-scanner": "Known vulnerable dependencies and licenses",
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
};

export function CoverageView({ scan }: { scan: Scan }) {
  const inv = scan.coverage.inventory;
  const analyzers = Object.entries(scan.coverage.analyzers ?? {});
  const skipped = { ...(scan.coverage.extraction?.skipped ?? {}), ...(inv?.skipped ?? {}) };
  const excluded = scan.coverage.risk?.excluded_findings ?? {};

  return (
    <div className="grid gap-10 md:grid-cols-2">
      <section>
        <h3 className="font-medium">What ran</h3>
        <table className="mt-2 w-full border-collapse text-left text-sm">
          <caption className="sr-only">Analyzers and their results</caption>
          <thead className="border-b border-ink text-muted">
            <tr>
              <th scope="col" className="py-2 pr-4 font-medium">Analyzer</th>
              <th scope="col" className="py-2 pr-4 font-medium">Result</th>
              <th scope="col" className="py-2 text-right font-medium">Findings</th>
            </tr>
          </thead>
          <tbody>
            {analyzers.map(([name, a]) => {
              const status = STATUS_TEXT[a.status] ?? { text: a.status, tone: "" };
              return (
                <tr key={name} className="border-b border-rule align-top">
                  <td className="py-2 pr-4">
                    {name} <span className="font-mono text-xs text-muted">{a.version}</span>
                    <p className="text-xs text-muted">{ANALYZER_PURPOSE[name]}</p>
                  </td>
                  <td className={`py-2 pr-4 ${status.tone}`}>
                    {status.text}
                    {a.error && <p className="text-xs text-muted">{SKIP_REASON[a.error] ?? a.error}</p>}
                  </td>
                  <td className="py-2 text-right tabular-nums">{a.findings}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      <section>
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
          <p className="mt-3 text-sm text-muted">
            Languages present: {Object.entries(inv.languages).map(([l, n]) => `${l} (${n})`).join(", ")}.
            Security rules cover Python; secret scanning covers all text files.
          </p>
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
