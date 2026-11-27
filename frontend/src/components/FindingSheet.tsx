import { Copy } from "lucide-react";
import { ToastRegion, useConsole } from "./ConsoleUI";
import { useEffect, useId, useRef } from "react";

import { useFindingHistory, useUpdateFinding } from "../api/hooks";
import type { Finding } from "../api/types";
import { CATEGORY_LABEL, formatDate } from "../lib/text";
import { SeverityBadge } from "./SeverityBadge";

function safeExternalUrl(value: unknown): string | null {
  if (typeof value !== "string") return null;
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.toString() : null;
  } catch {
    return null;
  }
}

/**
 * Finding detail in a native modal <dialog>: focus is trapped and restored by
 * the browser, Escape closes it, and the page behind becomes inert.
 */
export function FindingSheet({
  scanId,
  finding,
  onClose,
  onUpdate,
}: {
  scanId: string;
  finding: Finding | null;
  onClose: () => void;
  onUpdate: (finding: Finding) => void;
}) {
  const { toast } = useConsole();
  const copy = (value: string) => {
    if (!navigator.clipboard) {
      toast("Could not copy", "error");
      return;
    }
    void navigator.clipboard.writeText(value).then(
      () => toast("Copied to clipboard"),
      () => toast("Could not copy", "error"),
    );
  };
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const closeTimer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(closeTimer.current), []);
  function close() {
    const dialog = ref.current;
    if (!dialog?.open || dialog.classList.contains("closing")) return;
    if (!window.matchMedia?.("(prefers-reduced-motion: no-preference)").matches) {
      dialog.close();
      return;
    }
    dialog.classList.add("closing");
    closeTimer.current = window.setTimeout(() => {
      dialog.classList.remove("closing");
      dialog.close();
    }, 150);
  }

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (finding && !dialog.open) dialog.showModal?.();
    if (!finding && dialog.open) dialog.close?.();
  }, [finding]);

  const link =
    safeExternalUrl(finding?.details["more_info"]) ??
    safeExternalUrl(finding?.details["rule_url"]) ??
    safeExternalUrl(finding?.details["osv_url"]);

  return (
    <dialog
      ref={ref}
      className="sheet"
      aria-labelledby={titleId}
      onClose={onClose}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
    >
      {finding && (
        <div className="flex h-full flex-col">
          <div className="flex items-start gap-4 border-b border-rule px-6 py-4">
            <div className="flex-1">
              <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
                <SeverityBadge severity={finding.severity} />
                <span>{CATEGORY_LABEL[finding.category]}</span>
                <span>{finding.confidence} confidence</span>
              </div>
              <h2 id={titleId} className="mt-2 text-lg font-semibold">
                {finding.title}
              </h2>
            </div>
            <button
              type="button"
              onClick={close}
              className="rounded border border-rule px-3 py-1 text-sm hover:border-ink"
            >
              Close
            </button>
          </div>

          <div className="flex-1 space-y-6 overflow-y-auto scroll-pb-5 px-6 pt-5 pb-10 text-sm">
            {finding.source === "ai" && (
              <p className="border-l-4 border-accent bg-accent-soft px-3 py-2">
                AI suggestion. Not reported by a scanner and not verified; confirm it before acting. It does
                not affect the risk score.
              </p>
            )}
            <section>
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-medium">Location</h3>
                <button type="button" className="control" onClick={() => copy(finding.file_path)}>
                  <Copy size={14} aria-hidden="true" /> Copy path
                </button>
              </div>
              <p className="mt-1 font-mono text-xs break-all">
                {finding.file_path}
                {finding.line_start ? `, line ${finding.line_start}` : ""}
                {finding.line_end && finding.line_end !== finding.line_start ? `–${finding.line_end}` : ""}
              </p>
            </section>
            <section>
              <h3 className="font-medium">What was found</h3>
              <p className="mt-1 whitespace-pre-line">{finding.description}</p>
            </section>
            {finding.evidence && (
              <section>
                <h3 className="font-medium">Evidence</h3>
                <p className="mt-1 text-xs text-muted">
                  Credential-like values are replaced with [REDACTED].
                </p>
                <pre className="mt-2 overflow-x-auto bg-sheet p-3 font-mono text-xs leading-relaxed">
                  <code>
                    {finding.evidence.split("\n").map((line, n) => (
                      <span key={n} className="block">
                        <span aria-hidden="true" className="mr-4 inline-block w-8 text-right text-muted">
                          {(finding.line_start ?? 1) + n}
                        </span>
                        {line}
                      </span>
                    ))}
                  </code>
                </pre>
              </section>
            )}
            <section>
              <h3 className="font-medium">How to fix</h3>
              <p className="mt-1 whitespace-pre-line">{finding.remediation}</p>
            </section>
            <section>
              <h3 className="font-medium">Reference</h3>
              <dl className="mt-1 grid grid-cols-[7rem_1fr] gap-y-1">
                <dt className="text-muted">Tool</dt>
                <dd>{finding.tool}</dd>
                <dt className="text-muted">Rule</dt>
                <dd className="flex flex-wrap items-center gap-2 break-all font-mono text-xs">
                  {finding.rule_id}
                  <button type="button" className="control" onClick={() => copy(finding.rule_id)}>
                    <Copy size={14} aria-hidden="true" /> Copy rule
                  </button>
                </dd>
                {finding.cwe && (
                  <>
                    <dt className="text-muted">Weakness</dt>
                    <dd>{finding.cwe}</dd>
                  </>
                )}
                <dt className="text-muted">Status</dt>
                <dd>{finding.status.replace("_", " ")}</dd>
              </dl>
              {link && (
                <a
                  href={link}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="mt-2 inline-block text-accent underline"
                >
                  Rule documentation
                </a>
              )}
            </section>
            <StatusForm
              key={finding.id}
              scanId={scanId}
              finding={finding}
              onUpdate={onUpdate}
            />
            <StatusHistory scanId={scanId} findingId={finding.id} />
            <ToastRegion drawer />
          </div>
        </div>
      )}
    </dialog>
  );
}

function StatusHistory({ scanId, findingId }: { scanId: string; findingId: string }) {
  const history = useFindingHistory(scanId, findingId);
  return (
    <section className="space-y-2 border-t border-rule pt-4" aria-label="Status history">
      <h3 className="font-medium">Status history</h3>
      {history.isPending && <p role="status">Loading status history…</p>}
      {history.isError && <p role="alert">Could not load status history.</p>}
      {history.data?.length === 0 && <p className="text-muted">No status changes yet.</p>}
      {!!history.data?.length && (
        <ol className="space-y-4 border-l-2 border-accent pl-4">
          {history.data.map((entry) => (
            <li key={entry.id}>
              <time dateTime={entry.created_at} className="text-xs text-muted">
                {formatDate(entry.created_at)}
              </time>
              <p>
                {entry.old_status.replaceAll("_", " ")} → {entry.new_status.replaceAll("_", " ")}
              </p>
              <p className="break-words text-muted">{entry.reason}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function StatusForm({
  scanId,
  finding,
  onUpdate,
}: {
  scanId: string;
  finding: Finding;
  onUpdate: (finding: Finding) => void;
}) {
  const { toast } = useConsole();
  const update = useUpdateFinding(scanId);
  return (
    <form
      className="space-y-2 border-t border-rule pt-4"
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const values = new FormData(form);
        update.mutate(
          {
            id: finding.id,
            status: String(values.get("status")),
            reason: String(values.get("reason")),
          },
          {
            onSuccess: (saved) => {
              onUpdate(saved);
              const reason = form.elements.namedItem("reason");
              if (reason instanceof HTMLTextAreaElement) reason.value = "";
              toast("Finding status saved");
            },
          },
        );
      }}
    >
      <fieldset disabled={update.isPending} className="space-y-2">
        <legend className="font-medium">Update finding status</legend>
        <p className="text-muted">Status applies across scans. Past risk scores stay as recorded.</p>
        <label className="block">
          New status
          <select
            name="status"
            defaultValue={finding.status}
            className="ml-2 rounded border border-rule bg-panel"
          >
            <option value="open">Open</option>
            <option value="resolved">Resolved</option>
            <option value="false_positive">False positive</option>
            <option value="accepted_risk">Accepted risk</option>
          </select>
        </label>
        <label className="block">
          Reason
          <textarea
            name="reason"
            required
            maxLength={500}
            className="block w-full rounded border border-rule bg-panel p-2"
          />
        </label>
        <button type="submit" className="scroll-mb-2 rounded border border-rule px-3 py-1">
          Save status
        </button>
      </fieldset>
      {update.isError && <p role="alert">Could not save the finding status.</p>}
    </form>
  );
}
