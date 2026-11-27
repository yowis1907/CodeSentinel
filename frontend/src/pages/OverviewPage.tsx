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
import { useOverview, useScans } from "../api/hooks";
import type { Severity } from "../api/types";
import { Retry, Skeleton } from "../components/ConsoleUI";
import { SeverityBadge } from "../components/SeverityBadge";
import { CountUp } from "../components/CountUp";
import { RiskTrend } from "../components/RiskTrend";
import { ScanStatusBadge } from "../components/ScanStatusBadge";

const levels: Severity[] = ["critical", "high", "medium", "low", "info"];

export function OverviewPage() {
  const overview = useOverview();
  const recent = useScans(0, { limit: 5 });
  const [repository, setRepository] = useState("");
  const data = overview.data;
  const repos = data?.repositories ?? [];
  const selected = repos.find((repo) => repo.url === repository) ?? repos[0];
  const latest = repos.reduce<(typeof repos)[number]["risk_history"][number] | undefined>((best, repo) => {
    const point = repo.risk_history.at(-1);
    return point && (!best || Date.parse(point.created_at) > Date.parse(best.created_at)) ? point : best;
  }, undefined);
  const severity = levels.map((level) => ({
    level,
    count: data?.exposure.by_severity[level] ?? 0,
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
      {overview.isPending && <Skeleton label="Loading overview" />}
      {overview.isError && <Retry retry={() => void overview.refetch()}>Overview could not be loaded.</Retry>}
      {data && (
        <>
          <div className="metrics">
            {[
              { to: "/scans", label: "Total scans", value: data.scans.total, Icon: LayoutDashboard },
              {
                to: "/scans?status=active", label: "Active scans",
                value: data.scans.active,
                Icon: Activity,
              },
              { to: latest ? "/scans/" + latest.scan_id : "/scans", label: "Latest risk in view", value: latest?.risk ?? "\u2014", Icon: ShieldCheck },
              { to: "/scans", label: "Repositories", value: data.repositories_total, Icon: GitFork },
            ].map(({ label, value, Icon, to }) => (
              <Link to={to} className="card metric-link" key={label}>
                <Icon aria-hidden="true" size={18} className="mb-4 text-accent" />
                <p className="text-sm text-muted">{label}</p>
                <p className="mt-2 text-3xl font-bold">{typeof value === "number" ? <CountUp value={value} decimals={Icon === ShieldCheck ? 1 : 0} /> : value}</p>
              </Link>
            ))}
          </div>
          <div className="panels">
            <section className="card">
              <h2 className="font-bold">Open findings by severity</h2>
              <p className="mt-1 text-xs text-muted">Latest finished scan per repository</p>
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
                    <span className="font-mono text-xs"><CountUp value={count} /></span>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2 className="font-bold">Repository risk trend</h2>
              {repos.length > 0 && (
                <select
                  aria-label="Trend repository"
                  className="mt-3 max-w-full rounded border border-rule bg-sheet px-2 text-sm"
                  value={selected?.url ?? ""}
                  onChange={(e) => setRepository(e.target.value)}
                >
                  {repos.map((repo) => <option key={repo.url} value={repo.url}>{repo.owner}/{repo.name}</option>)}
                </select>
              )}
              <RiskTrend key={selected?.url} points={(selected?.risk_history ?? []).map((point) => ({
                id: point.scan_id, date: point.created_at, score: point.risk,
              }))} />
            </section>
          </div>
          <section className="card">
            <div className="flex items-center justify-between gap-3">
              <h2 className="font-bold">Recent scans</h2>
              <Link to="/scans" className="control">
                View all <ArrowUpRight size={16} aria-hidden="true" />
              </Link>
            </div>
            {recent.isPending && <Skeleton label="Loading recent scans" />}
            {recent.isError && <Retry retry={() => void recent.refetch()}>Recent scans could not be loaded.</Retry>}
            {recent.data && (recent.data.items.length ? (
              <ul className="mt-3 divide-y divide-rule stagger">
                {recent.data.items.map((scan) => (
                  <li key={scan.id}>
                    <Link
                      to={"/scans/" + scan.id}
                      className="flex flex-wrap items-center gap-3 py-3 text-sm hover:text-accent"
                    >
                      <Crosshair size={17} aria-hidden="true" />
                      <strong className="min-w-0">{scan.repository.owner}/{scan.repository.name}</strong>
                      <span className="ml-auto"><ScanStatusBadge status={scan.status} /></span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-4 text-sm text-muted">
                No scans yet. Add a public GitHub repository to see its results here.
              </p>
            ))}
          </section>
        </>
      )}
    </section>
  );
}
