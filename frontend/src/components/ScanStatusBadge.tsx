import { Activity, CircleCheck, CircleMinus, CircleX, Clock, TriangleAlert } from "lucide-react";
import type { ScanStatus } from "../api/types";
import { STATUS_LABEL } from "../lib/text";

const styles = {
  queued: { Icon: Clock, tone: "text-muted" },
  running: { Icon: Activity, tone: "text-accent active-status" },
  completed: { Icon: CircleCheck, tone: "text-ok" },
  partial: { Icon: TriangleAlert, tone: "text-warn" },
  failed: { Icon: CircleX, tone: "text-fail" },
  cancelled: { Icon: CircleMinus, tone: "text-muted" },
};

export function ScanStatusBadge({ status }: { status: ScanStatus }) {
  const { Icon, tone } = styles[status];
  return (
    <span className={"status-badge " + tone}>
      <Icon size={14} aria-hidden="true" />
      {STATUS_LABEL[status]}
    </span>
  );
}
