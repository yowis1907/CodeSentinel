import { AlertCircle, AlertTriangle, ArrowDown, Info, OctagonAlert } from "lucide-react";
import type { Severity } from "../api/types";
import { SEVERITY_LABEL } from "../lib/text";

const marks = {
  critical: [OctagonAlert, "text-sev-critical"],
  high: [AlertTriangle, "text-sev-high"],
  medium: [AlertCircle, "text-sev-medium"],
  low: [ArrowDown, "text-sev-low"],
  info: [Info, "text-sev-info"],
} as const;

export function SeverityBadge({ severity }: { severity: Severity }) {
  const [Icon, color] = marks[severity];
  return (
    <span
      className={
        "inline-flex items-center gap-1.5 rounded-md bg-sheet px-2 py-1 text-xs font-semibold " + color
      }
    >
      <Icon size={14} aria-hidden="true" />
      {SEVERITY_LABEL[severity]}
    </span>
  );
}
