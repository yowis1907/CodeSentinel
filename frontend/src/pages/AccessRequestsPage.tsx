import { useRef, useState } from "react";
import { Link } from "react-router";
import { PAGE_SIZE, useRegistrations, useReviewRegistration, type ApprovalStatus } from "../api/accountReviews";
import { ApiError } from "../api/client";
import { useMe } from "../api/hooks";
import { useConsole } from "../components/ConsoleUI";
import { describeError } from "../lib/text";

const filters = ["pending", "approved", "rejected"] as const;
const labels = { pending: "Pending", approved: "Approved", rejected: "Rejected" };

export function AccessRequestsPage() {
  const isAdmin = useMe().data?.role === "admin";
  const [status, setStatus] = useState<ApprovalStatus>("pending");
  const [offset, setOffset] = useState(0);
  const [decision, setDecision] = useState<{ id: string; email: string; action: "approve" | "reject" } | null>(null);
  const [reason, setReason] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const requests = useRegistrations(status, offset, isAdmin);
  const review = useReviewRegistration();
  const { toast } = useConsole();

  if (!isAdmin || (requests.error instanceof ApiError && requests.error.status === 403)) {
    return <section className="card motion-in">
      <h1 className="page-title">403 · Access denied</h1>
      <p className="mt-2 text-muted">Access requests are available to administrators.</p>
      <Link to="/" className="control mt-4">Back to overview</Link>
    </section>;
  }

  function open(id: string, email: string, action: "approve" | "reject") {
    setDecision({ id, email, action });
    setReason("");
    dialog.current?.showModal();
  }

  return (
    <section className="motion-in grid gap-5">
      <h1 className="page-title">Access requests</h1>
      <nav aria-label="Request status" className="flex flex-wrap gap-2">
        {filters.map((value) => <button type="button" key={value} className="control aria-pressed:bg-accent-soft"
          aria-pressed={status === value} onClick={() => { setStatus(value); setOffset(0); }}>{labels[value]}</button>)}
      </nav>
      <div className="card grid gap-3">
        {requests.isPending && <p role="status">Loading requests…</p>}
        {requests.isError && <p role="alert">Could not load access requests.</p>}
        {requests.data?.length === 0 && <p className="text-muted">No {status} requests on this page.</p>}
        <ul className="grid gap-3">
          {requests.data?.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-3">
              <div className="min-w-0 break-all">
                <p className="font-medium">{item.email}</p>
                <time className="text-sm text-muted" dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time>
              </div>
              {status === "pending" && <div className="flex gap-2">
                <button type="button" className="control" onClick={() => open(item.id, item.email, "approve")}>Approve</button>
                <button type="button" className="control" onClick={() => open(item.id, item.email, "reject")}>Reject</button>
              </div>}
            </li>
          ))}
        </ul>
        <div className="flex gap-2">
          {offset > 0 && <button className="control" onClick={() => setOffset(offset - PAGE_SIZE)}>Previous</button>}
          {requests.data?.length === PAGE_SIZE && <button className="control" onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button>}
        </div>
      </div>
      <dialog ref={dialog} className="modal" aria-labelledby="review-title" onCancel={(event) => {
        if (review.isPending) event.preventDefault();
      }}>
        <form className="motion-in grid gap-4" onSubmit={async (event) => {
          event.preventDefault();
          if (!decision || review.isPending || (decision.action === "reject" && !reason.trim())) return;
          try {
            await review.mutateAsync({ id: decision.id, action: decision.action, reason: reason.trim() });
            dialog.current?.close();
            toast(decision.action === "approve" ? "Access approved." : "Access rejected.");
          } catch (error) {
            dialog.current?.close();
            toast(describeError(error instanceof ApiError ? error.code : null), "error");
          }
        }}>
          <h2 id="review-title" className="text-lg font-semibold">{decision?.action === "reject" ? "Reject access" : "Approve access"}</h2>
          <p className="break-all">{decision?.email}</p>
          {decision?.action === "reject" && <label>
            Reason
            <textarea className="mt-1 w-full rounded border border-rule bg-panel p-2" value={reason}
              onChange={(event) => setReason(event.target.value)} required maxLength={500} />
          </label>}
          <div className="flex justify-end gap-2">
            <button type="button" className="control" disabled={review.isPending} onClick={() => dialog.current?.close()}>Cancel</button>
            <button type="submit" className="cta" disabled={review.isPending || (decision?.action === "reject" && !reason.trim())}>
              {decision?.action === "reject" ? "Confirm rejection" : "Confirm approval"}
            </button>
          </div>
        </form>
      </dialog>
    </section>
  );
}
