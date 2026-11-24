import type { Severity } from "../api/types";
import { SEVERITY_LABEL } from "../lib/text";

const STYLE: Record<Severity, string> = {
  critical: "text-sev-critical border-sev-critical",
  high: "text-sev-high border-sev-high",
  medium: "text-sev-medium border-sev-medium",
  low: "text-sev-low border-sev-low",
  info: "text-sev-info border-sev-info",
};

// Shape and text, not colour alone, carry the severity (WCAG 1.4.1).
const MARK: Record<Severity, string> = {
  critical: "■■■■",
  high: "■■■□",
  medium: "■■□□",
  low: "■□□□",
  info: "□□□□",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm border px-1.5 py-0.5 text-xs font-medium ${STYLE[severity]}`}
    >
      <span aria-hidden="true" className="text-[0.55rem] tracking-[0.15em]">
        {MARK[severity]}
      </span>
      {SEVERITY_LABEL[severity]}
    </span>
  );
}
