import type { Scan, Severity } from "../api/types";
import { ASSESSMENT, SEVERITY_LABEL, SEVERITY_ORDER } from "../lib/text";

export function RiskNumber({ value }: { value: number | null }) {
  if (value === null) return <span className="text-muted">—</span>;
  return <span className="tabular-nums">{value.toFixed(1)}</span>;
}

const CATEGORIES: { key: keyof Scan["risk"]; label: string }[] = [
  { key: "security", label: "Security" },
  { key: "secrets", label: "Secrets" },
  { key: "dependencies", label: "Dependencies" },
  { key: "quality", label: "Code quality" },
];

function band(value: number): string {
  if (value >= 70) return "bg-sev-critical";
  if (value >= 40) return "bg-sev-high";
  if (value >= 15) return "bg-sev-medium";
  return "bg-sev-low";
}

/**
 * The scan's verdict. The headline is the assessment in words; the number is
 * secondary and always shown with its caveat (FR-RISK-2).
 */
export function Verdict({ scan }: { scan: Scan }) {
  const { risk, coverage } = scan;
  if (!risk.assessment || risk.overall === null) return null;
  const copy = ASSESSMENT[risk.assessment];
  const bySeverity = coverage.findings?.by_severity ?? {};
  const counted = SEVERITY_ORDER.filter((s) => (bySeverity[s] ?? 0) > 0);
  const floors = coverage.risk?.floors_applied ?? [];

  return (
    <section aria-labelledby="verdict" className="grid gap-8 border-y border-ink py-6 md:grid-cols-[1fr_20rem]">
      <div>
        <h2 id="verdict" className="text-3xl font-semibold tracking-tight">
          {copy.headline}
        </h2>
        {counted.length > 0 && (
          <p className="mt-2 text-lg">
            {counted
              .map((s: Severity) => `${bySeverity[s]} ${SEVERITY_LABEL[s].toLowerCase()}`)
              .join(", ")}
          </p>
        )}
        <p className="mt-3 max-w-prose text-sm text-muted">{copy.caveat}</p>
        {floors.includes("exposed_secret") && (
          <p className="mt-3 max-w-prose text-sm">
            A probable credential was found in non-test code; the overall risk is raised to at least 50.
          </p>
        )}
        {floors.includes("critical_finding") && (
          <p className="mt-3 max-w-prose text-sm">
            A high-confidence critical finding raises the overall risk to at least 70.
          </p>
        )}
      </div>

      <div>
        <p className="flex items-baseline justify-between">
          <span className="text-sm text-muted">Risk score</span>
          <span>
            <span className="text-3xl font-semibold tabular-nums">{risk.overall.toFixed(1)}</span>
            <span className="text-sm text-muted"> / 100</span>
          </span>
        </p>
        <dl className="mt-3 space-y-2">
          {CATEGORIES.map(({ key, label }) => {
            const value = (risk[key] as number | null) ?? 0;
            return (
              <div key={key} className="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-2 text-sm">
                <dt className="text-muted">{label}</dt>
                <dd className="h-2 bg-rule" aria-hidden="true">
                  <div className={`h-2 ${band(value)}`} style={{ width: `${value}%` }} />
                </dd>
                <dd className="text-right tabular-nums">{value.toFixed(0)}</dd>
              </div>
            );
          })}
        </dl>
        <p className="mt-3 text-xs text-muted">
          0 is lowest risk. Scoring model v{risk.model_version}; AI suggestions and license
          findings are not counted.
        </p>
      </div>
    </section>
  );
}
