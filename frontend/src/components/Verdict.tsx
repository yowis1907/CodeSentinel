import { useEffect, useState } from "react";
import { SeverityBadge } from "./SeverityBadge";
import type { Scan } from "../api/types";
import { ASSESSMENT, SEVERITY_ORDER } from "../lib/text";

export function RiskNumber({ value }: { value: number | null }) {
  if (value === null) return <span className="text-muted">—</span>;
  return <span className="tabular-nums">{value.toFixed(1)}</span>;
}

function CountUp({ value }: { value: number }) {
  const [progress, setProgress] = useState(1);
  useEffect(() => {
    if (!window.matchMedia?.("(prefers-reduced-motion: no-preference)").matches) return;
    let frame: number;
    const start = performance.now();
    function tick(now: number) {
      const next = Math.min(1, (now - start) / 400);
      setProgress(next);
      if (next < 1) frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [value]);
  return (
    <>
      <span className="sr-only">{value.toFixed(1)}</span>
      <span aria-hidden="true">{(value * progress).toFixed(1)}</span>
    </>
  );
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
    <section aria-labelledby="verdict" className="card motion-in grid gap-6 xl:grid-cols-[1fr_1fr]">
      <div>
        <h2 id="verdict" className="text-3xl font-semibold tracking-tight">
          {copy.headline}
        </h2>
        {counted.length > 0 && (
          <ul className="mt-3 flex flex-wrap gap-2">
            {counted.map((severity) => (
              <li key={severity} className="flex items-center gap-1">
                <SeverityBadge severity={severity} />
                <span className="font-mono text-xs">{bySeverity[severity]}</span>
              </li>
            ))}
          </ul>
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
        <div className="mb-4 flex items-center gap-4">
          <svg width="92" height="92" viewBox="0 0 40 40" aria-hidden="true">
            <circle cx="20" cy="20" r="16" fill="none" stroke="var(--color-rule)" strokeWidth="3" />
            <g transform="rotate(-90 20 20)">
              <circle
                className="risk-arc"
                cx="20"
                cy="20"
                r="16"
                fill="none"
                stroke="var(--color-accent)"
                strokeWidth="3"
                pathLength="100"
                strokeDasharray={risk.overall + " 100"}
              />
            </g>
          </svg>
          <p className="grid gap-1">
            <span className="text-sm text-muted">Risk score</span>
            <span>
              <span className="text-3xl font-semibold tabular-nums">
                <CountUp value={risk.overall} />
              </span>
              <span className="text-sm text-muted"> / 100</span>
            </span>
          </p>
        </div>
        <dl className="mt-3 space-y-2">
          {CATEGORIES.map(({ key, label }) => {
            const value = (risk[key] as number | null) ?? 0;
            return (
              <div key={key} className="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-2 text-sm">
                <dt className="text-muted">{label}</dt>
                <dd className="h-2 bg-rule" aria-hidden="true">
                  <div className={`bar-fill h-2 rounded ${band(value)}`} style={{ width: `${value}%` }} />
                </dd>
                <dd className="text-right tabular-nums">{value.toFixed(0)}</dd>
              </div>
            );
          })}
        </dl>
        <p className="mt-3 text-xs text-muted">
          0 is lowest risk. Scoring model v{risk.model_version}; AI suggestions and license findings are not
          counted.
        </p>
      </div>
    </section>
  );
}
