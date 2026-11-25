import {
  Activity,
  ArrowUpRight,
  Crosshair,
  GitFork,
  LayoutDashboard,
  Plus,
  ShieldCheck,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { ACTIVE, useScans } from "../api/hooks";
import type { Severity } from "../api/types";
import { Retry, Skeleton } from "../components/ConsoleUI";
import { SeverityBadge } from "../components/SeverityBadge";
import { formatDate, STATUS_LABEL } from "../lib/text";

const levels: Severity[] = ["critical", "high", "medium", "low", "info"];

export function OverviewPage() {
  const scans = useScans(0, 100);
  const [repository, setRepository] = useState("");
  const items = scans.data?.items ?? [];
  const scored = items.filter((scan) => scan.risk.overall !== null);
  const name = (scan: (typeof items)[number]) => scan.repository.owner + "/" + scan.repository.name;
  const repos = [...new Set(scored.map(name))];
  const selected = repos.includes(repository) ? repository : repos[0];
  const trend = scored
    .filter((scan) => name(scan) === selected)
    .slice(0, 8)
    .reverse();
  const severity = levels.map((level) => ({
    level,
    count: items.reduce((sum, scan) => sum + (scan.coverage.findings?.by_severity[level] ?? 0), 0),
  }));
  const largest = Math.max(1, ...severity.map(({ count }) => count));
  return (
    <section className="grid gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Security overview</h1>
          <p className="mt-2 text-sm text-muted">Scan activity and risk across your repositories.</p>
        </div>
        <Link to="/scans#new-scan" className="cta">
          <Plus size={17} aria-hidden="true" /> New scan
        </Link>
      </header>
      {scans.isPending && <Skeleton label="Loading overview" />}
      {scans.isError && <Retry retry={() => void scans.refetch()}>Overview could not be loaded.</Retry>}
      {scans.data && (
        <>
          <div className="metrics">
            {[
              { label: "Total scans", value: scans.data.total, Icon: LayoutDashboard },
              {
                label: "Active scans",
                value: items.filter((scan) => ACTIVE.has(scan.status)).length,
                Icon: Activity,
              },
              { label: "Latest risk", value: scored[0]?.risk.overall ?? "—", Icon: ShieldCheck },
              { label: "Repositories in view", value: new Set(items.map(name)).size, Icon: GitFork },
            ].map(({ label, value, Icon }) => (
              <div className="card motion-in" key={label}>
                <Icon aria-hidden="true" size={18} className="mb-4 text-accent" />
                <p className="text-sm text-muted">{label}</p>
                <p className="mt-2 text-3xl font-bold">{value}</p>
              </div>
            ))}
          </div>
          {scans.data.total > items.length && (
            <p className="text-sm text-muted">
              Activity, findings and trends cover the latest {items.length} scans.
            </p>
          )}
          <div className="panels">
            <section className="card">
              <h2 className="font-bold">Findings by severity</h2>
              <p className="mt-1 text-xs text-muted">Recorded findings across the scans in view</p>
              <ul className="mt-4 grid gap-3">
                {severity.map(({ level, count }) => (
                  <li className="grid grid-cols-[92px_1fr_auto] items-center gap-3" key={level}>
                    <SeverityBadge severity={level} />
                    <meter
                      className="meter bar-fill"
                      aria-label={level}
                      min={0}
                      max={largest}
                      value={count}
                    />
                    <span className="font-mono text-xs">{count}</span>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2 className="font-bold">Repository risk trend</h2>
              {repos.length ? (
                <>
                  <select
                    aria-label="Trend repository"
                    className="mt-3 max-w-full rounded border border-rule bg-sheet px-2 text-sm"
                    value={selected}
                    onChange={(e) => setRepository(e.target.value)}
                  >
                    {repos.map((repo) => (
                      <option key={repo}>{repo}</option>
                    ))}
                  </select>
                  <ol className="mt-4 grid gap-3">
                    {trend.map((scan) => (
                      <li
                        key={scan.id}
                        className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_32px] items-center gap-3 text-xs"
                      >
                        <Link to={"/scans/" + scan.id} className="text-accent underline">
                          {formatDate(scan.created_at)}
                        </Link>
                        <meter
                          className="meter bar-fill"
                          aria-label="Risk score"
                          min={0}
                          max={100}
                          value={scan.risk.overall ?? 0}
                        />
                        <span>{scan.risk.overall}</span>
                      </li>
                    ))}
                  </ol>
                </>
              ) : (
                <p className="mt-4 text-sm text-muted">
                  Risk history appears after a scan produces a score.
                </p>
              )}
            </section>
          </div>
          <section className="card">
            <div className="flex items-center justify-between gap-3">
              <h2 className="font-bold">Recent scans</h2>
              <Link to="/scans" className="control">
                View all <ArrowUpRight size={16} aria-hidden="true" />
              </Link>
            </div>
            {items.length ? (
              <ul className="mt-3 divide-y divide-rule">
                {items.slice(0, 5).map((scan) => (
                  <li key={scan.id}>
                    <Link
                      to={"/scans/" + scan.id}
                      className="flex flex-wrap items-center gap-3 py-3 text-sm hover:text-accent"
                    >
                      <Crosshair size={17} aria-hidden="true" />
                      <strong className="min-w-0">{name(scan)}</strong>
                      <span className="ml-auto text-muted">{STATUS_LABEL[scan.status]}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-4 text-sm text-muted">
                No scans yet. Add a public GitHub repository to see its results here.
              </p>
            )}
          </section>
        </>
      )}
    </section>
  );
}
