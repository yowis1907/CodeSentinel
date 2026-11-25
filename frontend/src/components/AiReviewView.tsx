import { Sparkles } from "lucide-react";
import { Retry, Skeleton } from "./ConsoleUI";
import { ApiError } from "../api/client";
import { useAiReview } from "../api/hooks";

const STATUS_TEXT: Record<string, string> = {
  skipped: "There were no code findings the AI review could look at.",
  refused: "The model declined to review this code.",
  truncated: "The AI reply was cut off and was discarded.",
  invalid_output: "The AI reply did not match the expected format and was discarded.",
  error: "The AI review could not be completed.",
};

const LIKELIHOOD: Record<string, string> = {
  low: "Probably a real issue",
  medium: "Unclear",
  high: "Possibly a false positive",
};

export function AiReviewView({ scanId }: { scanId: string }) {
  const review = useAiReview(scanId, true);

  if (review.isPending) return <Skeleton label="Loading AI review…" />;
  if (review.error instanceof ApiError && review.error.status === 404) {
    return <p className="text-muted">No AI review was recorded for this scan.</p>;
  }
  if (review.isError) return <Retry retry={() => void review.refetch()}>The AI review could not be loaded.</Retry>;

  const r = review.data;
  return (
    <div className="card space-y-6"><div className="flex items-center gap-2 text-warn"><Sparkles size={18} aria-hidden="true" /><strong>Unverified AI suggestions</strong></div>
      <p className="border-l-4 border-accent bg-accent-soft px-3 py-2 text-sm">
        These are AI-generated suggestions{r.model ? ` from ${r.model}` : ""}, not verified scanner
        results. They can be wrong and are not part of the risk score. {r.findings_sent} findings were
        sent with redacted code excerpts.
      </p>
      {r.status !== "ok" ? (
        <p>{STATUS_TEXT[r.status] ?? "The AI review is unavailable."}</p>
      ) : (
        <>
          <section>
            <h3 className="font-medium">Summary</h3>
            <p className="mt-1 whitespace-pre-line">{r.summary}</p>
          </section>
          <section>
            <h3 className="font-medium">Explanations</h3>
            {r.reviews.length === 0 ? (
              <p className="mt-1 text-muted">No explanations were returned.</p>
            ) : (
              <ol className="mt-2 space-y-4">
                {r.reviews.map((item) => (
                  <li key={item.finding_id} className="border-t border-rule pt-3">
                    <p className="text-sm text-muted">{LIKELIHOOD[item.false_positive_likelihood]}</p>
                    <p className="mt-1 whitespace-pre-line">{item.explanation}</p>
                    <p className="mt-2 text-sm">
                      <span className="font-medium">Suggested fix: </span>
                      <span className="whitespace-pre-line">{item.suggested_fix}</span>
                    </p>
                  </li>
                ))}
              </ol>
            )}
          </section>
          {r.dropped > 0 && (
            <p className="text-sm text-muted">
              {r.dropped} AI statements were dropped because they referred to code that was not sent.
            </p>
          )}
        </>
      )}
    </div>
  );
}
