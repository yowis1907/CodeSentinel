import { useRowEntrance } from "./useRowEntrance";
import { CountUp } from "./CountUp";
import { ArrowDownUp } from "lucide-react";
import { useSearchParams } from "react-router";
import { Retry, Skeleton } from "./ConsoleUI";
import { Fragment, useEffect, useId, useState } from "react";

import { type FindingQuery, useFindings } from "../api/hooks";
import type { Finding, Severity } from "../api/types";
import { CATEGORY_LABEL, SEVERITY_ORDER } from "../lib/text";
import { FindingSheet } from "./FindingSheet";
import { Pagination } from "./Pagination";
import { SeverityBadge } from "./SeverityBadge";

const CATEGORIES = ["security", "secret", "dependency", "quality", "license"];
const TOOLS = ["bandit", "gitleaks", "ruff", "osv-scanner"];

export function useDebounced<T>(value: T, ms = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(id);
  }, [value, ms]);
  return debounced;
}

function FilePath({ path, line }: { path: string; line?: number | null }) {
  const suffix = line ? ":" + line : "";
  return (
    <span className="file-location" role="group" title={path + suffix} aria-label={path + suffix}>
      <span className="file-path" dir="rtl" aria-hidden="true"><bdi dir="ltr">{path}</bdi></span>
      {suffix && <span aria-hidden="true">{suffix}</span>}
    </span>
  );
}

export function FindingsView({ scanId }: { scanId: string }) {
  const [params, setParams] = useSearchParams();
  const severity = params.getAll("severity");
  const category = params.get("category") ?? "";
  const tool = params.get("tool") ?? "";
  const search = params.get("finding") ?? "";
  const status = params.get("findingStatus") ?? "";
  const group = params.get("group") ?? "";
  const sort = params.get("findingSort") ?? "severity";
  const descending = params.get("direction") === "desc";
  function apply(key: string, values: string[]) {
    const next = new URLSearchParams(params);
    next.delete(key);
    values.filter(Boolean).forEach((value) => next.append(key, value));
    setParams(next, { replace: true });
    setOffset(0);
  }
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<Finding | null>(null);
  const q = useDebounced(search.trim());
  const ids = { search: useId(), category: useId(), tool: useId() };

  const filters: FindingQuery = {
    severity,
    category: category ? [category] : [],
    tool: tool ? [tool] : [],
    q,
    offset,
  };
  const findings = useFindings(scanId, filters, true);
  const counts = findings.data?.counts.severity ?? {};
  const rowEntrance = useRowEntrance(JSON.stringify([severity, category, tool, q, status, group, sort, descending, offset]), Boolean(findings.data?.total));

  function toggleSeverity(s: Severity) {
    setOffset(0);
    apply("severity", severity.includes(s) ? severity.filter((x) => x !== s) : [...severity, s]);
  }

  const rows = (findings.data?.items ?? []).filter((f) => !status || f.status === status);
  const groupKey = (f: Finding | undefined) =>
    group === "file" ? (f?.file_path ?? "") : group === "rule" ? (f?.rule_id ?? "") : "";
  rows.sort(
    (a, b) =>
      groupKey(a).localeCompare(groupKey(b)) ||
      (descending ? -1 : 1) *
        (sort === "title"
          ? a.title.localeCompare(b.title)
          : sort === "file"
            ? a.file_path.localeCompare(b.file_path)
            : sort === "tool"
              ? a.tool.localeCompare(b.tool)
              : SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity)),
  );
  function setSort(key: string) {
    const next = new URLSearchParams(params);
    next.set("findingSort", key);
    next.set("direction", key === sort && !descending ? "desc" : "asc");
    setParams(next, { replace: true });
  }

  return (
    <div className="card">
      <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
        <fieldset>
          <legend className="text-sm font-medium">Severity</legend>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {SEVERITY_ORDER.map((s) => {
              const on = severity.includes(s);
              return (
                <button
                  key={s}
                  type="button"
                  aria-pressed={on}
                  onClick={() => toggleSeverity(s)}
                  className={`rounded border px-2.5 py-1 text-sm ${on ? "border-accent bg-accent-soft text-ink" : "border-rule bg-panel hover:border-ink"}`}
                >
                  <SeverityBadge severity={s} />{" "}
                  <span className="tabular-nums opacity-75"><CountUp value={counts[s] ?? 0} /></span>
                </button>
              );
            })}
          </div>
        </fieldset>
        <div>
          <label htmlFor={ids.category} className="block text-sm font-medium">
            Category
          </label>
          <select
            id={ids.category}
            value={category}
            onChange={(e) => {
              apply("category", [e.target.value]);
              setOffset(0);
            }}
            className="mt-1 rounded border border-rule bg-panel px-2 py-1.5 text-sm"
          >
            <option value="">All</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {CATEGORY_LABEL[c]}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={ids.tool} className="block text-sm font-medium">
            Tool
          </label>
          <select
            id={ids.tool}
            value={tool}
            onChange={(e) => {
              apply("tool", [e.target.value]);
              setOffset(0);
            }}
            className="mt-1 rounded border border-rule bg-panel px-2 py-1.5 text-sm"
          >
            <option value="">All</option>
            {TOOLS.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </div>
        <div className="min-w-48 flex-1">
          <label htmlFor={ids.search} className="block text-sm font-medium">
            Search
          </label>
          <input
            id={ids.search}
            type="search"
            placeholder="Title, file or rule"
            value={search}
            maxLength={200}
            onChange={(e) => {
              apply("finding", [e.target.value]);
              setOffset(0);
            }}
            className="mt-1 w-full rounded border border-rule bg-panel px-3 py-1.5 text-sm"
          />
        </div>
      </div>

      <div className="mt-4 flex flex-wrap gap-3">
        <select
          className="control"
          aria-label="Finding status"
          value={status}
          onChange={(e) => apply("findingStatus", [e.target.value])}
        >
          <option value="">All finding statuses</option>
          <option value="open">Open</option>
          <option value="resolved">Resolved</option>
          <option value="false_positive">False positive</option>
          <option value="accepted_risk">Accepted risk</option>
        </select>
        <select
          className="control"
          aria-label="Group findings"
          value={group}
          onChange={(e) => apply("group", [e.target.value])}
        >
          <option value="">No grouping</option>
          <option value="file">Group by file</option>
          <option value="rule">Group by rule</option>
        </select>
        <span className="self-center text-xs text-muted">J / K to move between findings</span>
      </div>
      <div className="mt-6" aria-live="polite" aria-busy={findings.isFetching}>
        {findings.isPending && <Skeleton label="Loading findings" />}
        {findings.isError && (
          <Retry retry={() => void findings.refetch()}>Findings could not be loaded.</Retry>
        )}
        {findings.data && findings.data.total === 0 && (
          <p className="text-muted">No findings match these filters.</p>
        )}
        {findings.data && findings.data.total > 0 && (
          <>
            <div className="data-wrap">
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">Findings, most severe first</caption>
                <thead className="border-b border-ink text-muted">
                  <tr>
                    {(
                      [
                        ["severity", "Severity"],
                        ["title", "Finding"],
                        ["file", "Location"],
                        ["tool", "Source"],
                      ] as const
                    ).map(([key, label]) => (
                      <th
                        key={key}
                        scope="col"
                        aria-sort={
                          sort === key && !group ? (descending ? "descending" : "ascending") : undefined
                        }
                      >
                        <button
                          type="button"
                          className="inline-flex items-center gap-2"
                          onClick={() => setSort(key)}
                        >
                          {label}
                          <ArrowDownUp size={13} aria-hidden="true" />
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody ref={rowEntrance}>
                  {rows.map((f, index) => (
                    <Fragment key={f.id}>
                      {group && (index === 0 || groupKey(rows[index - 1]) !== groupKey(f)) && (
                        <tr>
                          <th colSpan={4} className="bg-sheet font-mono text-xs">
                            {group === "file" ? <FilePath path={groupKey(f)} /> : groupKey(f)}
                          </th>
                        </tr>
                      )}
                      <tr className="border-b border-rule align-top">
                        <td className="py-3 pr-4">
                          <SeverityBadge severity={f.severity} />
                        </td>
                        <td className="py-3 pr-4">
                          <button
                            type="button"
                            data-finding-row
                            onKeyDown={(e) => {
                              if (e.key !== "j" && e.key !== "k") return;
                              e.preventDefault();
                              const links = [
                                ...(e.currentTarget
                                  .closest("tbody")
                                  ?.querySelectorAll<HTMLButtonElement>("[data-finding-row]") ?? []),
                              ];
                              links[index + (e.key === "j" ? 1 : -1)]?.focus();
                            }}
                            onClick={() => setSelected(f)}
                            className="text-left font-medium text-accent hover:underline"
                          >
                            {f.title}
                          </button>
                          <p className="mt-0.5 text-muted">
                            {CATEGORY_LABEL[f.category]}
                            {f.details["scope"] === "development" && ", development dependency only"}
                            {f.confidence !== "high" && `, ${f.confidence} confidence`}
                            {f.status !== "open" && `, marked ${f.status.replace("_", " ")}`}
                          </p>
                        </td>
                        <td className="py-3 pr-4 font-mono text-xs">
                          <FilePath path={f.file_path} line={f.line_start} />
                        </td>
                        <td className="py-3">
                          {f.source === "ai" ? (
                            <span className="rounded-sm bg-accent-soft px-1.5 py-0.5 text-xs">
                              AI suggestion
                            </span>
                          ) : (
                            f.tool
                          )}
                        </td>
                      </tr>
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
            {(status || group || sort !== "severity" || descending) && (
              <p className="py-3 text-xs text-muted">
                Status, grouping and sorting apply to the current page.
              </p>
            )}
            {!rows.length && (
              <p className="py-3 text-muted">No findings match these filters on this page.</p>
            )}
            <Pagination
              total={findings.data.total}
              limit={findings.data.limit}
              offset={offset}
              onChange={setOffset}
            />
          </>
        )}
      </div>

      <FindingSheet
        scanId={scanId}
        finding={selected}
        onClose={() => setSelected(null)}
        onUpdate={(finding) => setSelected((current) => (current?.id === finding.id ? finding : current))}
      />
    </div>
  );
}
