import { useEffect, useId, useState } from "react";

import { type FindingQuery, useFindings } from "../api/hooks";
import type { Finding, Severity } from "../api/types";
import { CATEGORY_LABEL, SEVERITY_LABEL, SEVERITY_ORDER } from "../lib/text";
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

export function FindingsView({ scanId }: { scanId: string }) {
  const [severity, setSeverity] = useState<string[]>([]);
  const [category, setCategory] = useState("");
  const [tool, setTool] = useState("");
  const [search, setSearch] = useState("");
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

  function toggleSeverity(s: Severity) {
    setOffset(0);
    setSeverity((current) => (current.includes(s) ? current.filter((x) => x !== s) : [...current, s]));
  }

  return (
    <div>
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
                  className={`rounded border px-2.5 py-1 text-sm ${on ? "border-ink bg-ink text-white" : "border-rule bg-panel hover:border-ink"}`}
                >
                  {SEVERITY_LABEL[s]} <span className="tabular-nums opacity-75">{counts[s] ?? 0}</span>
                </button>
              );
            })}
          </div>
        </fieldset>
        <div>
          <label htmlFor={ids.category} className="block text-sm font-medium">Category</label>
          <select
            id={ids.category}
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              setOffset(0);
            }}
            className="mt-1 rounded border border-rule bg-panel px-2 py-1.5 text-sm"
          >
            <option value="">All</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{CATEGORY_LABEL[c]}</option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={ids.tool} className="block text-sm font-medium">Tool</label>
          <select
            id={ids.tool}
            value={tool}
            onChange={(e) => {
              setTool(e.target.value);
              setOffset(0);
            }}
            className="mt-1 rounded border border-rule bg-panel px-2 py-1.5 text-sm"
          >
            <option value="">All</option>
            {TOOLS.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </div>
        <div className="min-w-48 flex-1">
          <label htmlFor={ids.search} className="block text-sm font-medium">Search</label>
          <input
            id={ids.search}
            type="search"
            placeholder="Title, file or rule"
            value={search}
            maxLength={200}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
            className="mt-1 w-full rounded border border-rule bg-panel px-3 py-1.5 text-sm"
          />
        </div>
      </div>

      <div className="mt-6" aria-live="polite" aria-busy={findings.isFetching}>
        {findings.isError && <p role="alert" className="text-fail">Findings could not be loaded.</p>}
        {findings.data && findings.data.total === 0 && (
          <p className="text-muted">No findings match these filters.</p>
        )}
        {findings.data && findings.data.total > 0 && (
          <>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">Findings, most severe first</caption>
                <thead className="border-b border-ink text-muted">
                  <tr>
                    <th scope="col" className="py-2 pr-4 font-medium">Severity</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Finding</th>
                    <th scope="col" className="py-2 pr-4 font-medium">Location</th>
                    <th scope="col" className="py-2 font-medium">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {findings.data.items.map((f) => (
                    <tr key={f.id} className="border-b border-rule align-top">
                      <td className="py-3 pr-4"><SeverityBadge severity={f.severity} /></td>
                      <td className="py-3 pr-4">
                        <button
                          type="button"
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
                      <td className="py-3 pr-4 font-mono text-xs break-all">
                        {f.file_path}
                        {f.line_start ? `:${f.line_start}` : ""}
                      </td>
                      <td className="py-3">
                        {f.source === "ai" ? (
                          <span className="rounded-sm bg-accent-soft px-1.5 py-0.5 text-xs">AI suggestion</span>
                        ) : (
                          f.tool
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination total={findings.data.total} limit={findings.data.limit} offset={offset} onChange={setOffset} />
          </>
        )}
      </div>

      <FindingSheet scanId={scanId} finding={selected} onClose={() => setSelected(null)}
        onUpdate={(finding) => setSelected((current) => current?.id === finding.id ? finding : current)} />
    </div>
  );
}
