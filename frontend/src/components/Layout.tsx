import { Link, NavLink, Outlet, useNavigate } from "react-router";

import { useLogout, useMe } from "../api/hooks";
import { Logo } from "./Logo";

export function Layout() {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();

  return (
    <div className="min-h-dvh">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:bg-panel focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <header className="border-b border-rule bg-panel">
        <div className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-3 sm:px-6">
          <Link to="/scans" className="flex items-center gap-2 font-semibold tracking-tight">
            <Logo />
            CodeSentinel
          </Link>
          <nav aria-label="Main" className="flex gap-4 text-sm">
            <NavLink
              to="/scans"
              className={({ isActive }) =>
                isActive ? "font-semibold text-ink underline underline-offset-8" : "text-muted hover:text-ink"
              }
            >
              Scans
            </NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-4 text-sm">
            <span className="hidden text-muted sm:inline">{me.data?.email}</span>
            <button
              type="button"
              className="rounded border border-rule px-3 py-1.5 hover:border-ink"
              onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login") })}
            >
              Sign out
            </button>
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
        <Outlet />
      </main>
    </div>
  );
}
