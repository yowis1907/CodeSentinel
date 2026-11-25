import { useId, useState } from "react";

import { useDependencies } from "../api/hooks";
import { Retry, Skeleton } from "./ConsoleUI";
import type { Dependency, Coverage } from "../api/types";
import { useDebounced } from "./FindingsView";
import { Pagination } from "./Pagination";
import { SeverityBadge } from "./SeverityBadge";

const SCOPE_LABEL: Record<Dependency["scope"], string> = {
  runtime: "Runtime",
  development: "Development",
  unknown: "Unknown",
};

function relationship(dep: Dependency): string {
  if (dep.is_direct === true) return "Direct";
  if (dep.is_direct === false) return "Transitive";
  return "Unknown";
}

export function DependenciesView({
  scanId,
  summary,
}: {
  scanId: string;
  summary?: Coverage["dependencies"];
}) {
  const [vulnerableOnly, setVulnerableOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const q = useDebounced(search.trim());
  const ids = { search: useId(), vulnerable: useId() };
  const deps = useDependencies(scanId, { vulnerable: vulnerableOnly || undefined, q, offset }, true);

  return (
    <div className="card">
      <div className="mb-5 grid grid-cols-2 gap-2 sm:grid-cols-3">
        {[
          ["Total packages", summary?.total ?? "—"],
          ["Vulnerable", summary?.vulnerable ?? "—"],
          ["Unpinned on this page", deps.data?.items.filter((item) => !item.is_pinned).length ?? "—"],
        ].map(([label, value]) => (
          <div key={label} className="rounded-lg bg-sheet p-3">
            <p className="text-xs text-muted">{label}</p>
            <b className="text-xl">{value}</b>
          </div>
        ))}
      </div>
      {deps.data?.items.some((item) => !item.is_pinned) && (
        <p className="mb-4 rounded-lg bg-accent-soft p-3 text-sm">
          Unpinned dependencies may resolve to a different version.
        </p>
      )}
      <div className="flex flex-wrap items-end gap-6">
        <div className="min-w-48 flex-1">
          <label htmlFor={ids.search} className="block text-sm font-medium">
            Search packages
          </label>
          <input
            id={ids.search}
            type="search"
            value={search}
            maxLength={200}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
            className="mt-1 w-full rounded border border-rule bg-panel px-3 py-1.5 text-sm"
          />
        </div>
        <div className="flex items-center gap-2 pb-1.5">
          <input
            id={ids.vulnerable}
            type="checkbox"
            checked={vulnerableOnly}
            onChange={(e) => {
              setVulnerableOnly(e.target.checked);
              setOffset(0);
            }}
            className="size-4"
          />
          <label htmlFor={ids.vulnerable} className="text-sm">
            Only packages with known vulnerabilities
          </label>
        </div>
      </div>

      <div className="mt-6" aria-live="polite">
        {deps.isPending && <Skeleton label="Loading dependencies" />}
        {deps.isError && <Retry retry={() => void deps.refetch()}>Dependencies could not be loaded.</Retry>}
        {deps.data && deps.data.total === 0 && (
          <p className="text-muted">
            No dependencies match. Dependencies are read from requirement and lock files; repositories
            without them show nothing here.
          </p>
        )}
        {deps.data && deps.data.total > 0 && (
          <>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <caption className="sr-only">Dependencies, most advisories first</caption>
                <thead className="border-b border-ink text-muted">
                  <tr>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Package
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Used for
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      License
                    </th>
                    <th scope="col" className="py-2 font-medium">
                      Known vulnerabilities
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {deps.data.items.map((d) => (
                    <tr key={d.id} className="border-b border-rule align-top">
                      <td className="py-3 pr-4">
                        <span className="font-medium">{d.name}</span>{" "}
                        <span className="font-mono text-xs">{d.version ?? "unknown version"}</span>
                        {!d.is_pinned && (
                          <span className="ml-1 rounded border border-rule px-1 text-xs text-warn">
                            Unpinned
                          </span>
                        )}
                        <p className="text-xs text-muted">{d.manifest_path}</p>
                      </td>
                      <td className="py-3 pr-4">
                        {SCOPE_LABEL[d.scope]}
                        <p className="text-xs text-muted">{relationship(d)}</p>
                      </td>
                      <td className="py-3 pr-4">
                        {d.licenses.length ? (
                          d.licenses.join(", ")
                        ) : (
                          <span className="text-muted">Not reported</span>
                        )}
                      </td>
                      <td className="py-3">
                        {d.vulnerabilities.length === 0 ? (
                          <span className="text-muted">None known</span>
                        ) : (
                          <>
                            <ul className="space-y-1">
                              {d.vulnerabilities.map((v) => (
                                <li key={v.osv_id} className="flex flex-wrap items-center gap-2">
                                  <SeverityBadge severity={v.severity} />
                                  <a
                                    href={`https://osv.dev/vulnerability/${encodeURIComponent(v.osv_id)}`}
                                    target="_blank"
                                    rel="noreferrer noopener"
                                    className="font-mono text-xs text-accent underline"
                                  >
                                    {v.osv_id}
                                  </a>
                                </li>
                              ))}
                            </ul>
                            {d.recommended_version && (
                              <p className="mt-2 text-xs">
                                Upgrading to <span className="font-mono">{d.recommended_version}</span>{" "}
                                clears all advisories with a recorded fix.
                              </p>
                            )}
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              total={deps.data.total}
              limit={deps.data.limit}
              offset={offset}
              onChange={setOffset}
            />
          </>
        )}
      </div>
    </div>
  );
}
