import {
  ChevronRight,
  UserCheck,
  Crosshair,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Plus,
  Search,
  Sun,
  X,
} from "lucide-react";
import { useEffect, useRef } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { useLogout, useMe } from "../api/hooks";
import { NotificationBell } from "./NotificationBell";
import { Brand, useConsole } from "./ConsoleUI";

export function Layout() {
  const me = useMe();
  const logout = useLogout();
  const navigate = useNavigate();
  const location = useLocation();
  const main = useRef<HTMLElement>(null);
  const command = useRef<HTMLDialogElement>(null);
  const navigation = useRef<HTMLDialogElement>(null);
  const { theme, toggleTheme } = useConsole();
  const ThemeIcon = theme === "dark" ? Sun : Moon;
  const isScans = location.pathname.startsWith("/scans");
  const isDetail = isScans && location.pathname !== "/scans";
  const signOut = () => logout.mutate(undefined, { onSettled: () => navigate("/login") });
  const showCommand = () => {
    if (command.current?.open) return;
    command.current?.showModal();
    command.current?.querySelector<HTMLInputElement>("input")?.focus();
  };
  useEffect(() => {
    main.current?.focus();
  }, [location.pathname]);
  useEffect(() => {
    if (location.hash === "#new-scan")
      document.getElementById("new-scan")?.scrollIntoView?.({ block: "start" });
  }, [location.hash]);
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        showCommand();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);

  const nav = (
    <nav aria-label="Main" className="grid gap-2">
      <NavLink to="/" end className="control justify-start" onClick={() => navigation.current?.close()}>
        <LayoutDashboard size={17} aria-hidden="true" /> Overview
      </NavLink>
      <NavLink to="/scans" className="control justify-start" onClick={() => navigation.current?.close()}>
        <Crosshair size={17} aria-hidden="true" /> Scans
      </NavLink>
      {me.data?.role === "admin" && (
        <NavLink to="/admin/registrations" className="control justify-start" onClick={() => navigation.current?.close()}>
          <UserCheck size={17} aria-hidden="true" /> Access requests
        </NavLink>
      )}
    </nav>
  );
  return (
    <div className="console">
      <a
        href="#main"
        className="sr-only z-30 focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:bg-panel focus:p-3"
      >
        Skip to content
      </a>
      <aside className="rail">
        <Link to="/">
          <Brand />
        </Link>
        {nav}
        <div className="mt-auto border-t border-rule pt-4 text-xs text-muted">
          Repository security workspace
        </div>
      </aside>
      <div className="min-w-0">
        <header className="topbar">
          <button
            type="button"
            className="control mobile-menu"
            aria-label="Open navigation"
            onClick={() => navigation.current?.showModal()}
          >
            <Menu size={18} aria-hidden="true" />
          </button>
          <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-2 text-sm">
            {isDetail ? (
              <>
                <Link to="/scans" className="text-muted">
                  Scans
                </Link>
                <ChevronRight size={14} aria-hidden="true" />
                <span aria-current="page">Scan detail</span>
              </>
            ) : (
              <span aria-current="page">{location.pathname === "/admin/registrations" ? "Access requests" : isScans ? "Scans" : "Overview"}</span>
            )}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              className="control"
              aria-label="Command palette, Ctrl K"
              onClick={showCommand}
            >
              <Search size={16} aria-hidden="true" />
              <kbd className="hidden font-mono text-xs text-muted sm:inline">Ctrl K</kbd>
            </button>
            <button
              type="button"
              className="control"
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              onClick={toggleTheme}
            >
              <ThemeIcon size={16} aria-hidden="true" />
            </button>
            <NotificationBell isAdmin={me.data?.role === "admin"} />
            <details className="relative">
              <summary className="control list-none" aria-label="Account menu">
                {me.data?.email.slice(0, 1).toUpperCase() ?? "U"}
              </summary>
              <div className="card absolute right-0 z-10 mt-2 grid w-52 gap-3 break-all">
                <span className="text-sm text-muted">{me.data?.email}</span>
                <button type="button" className="control" onClick={signOut}>
                  <LogOut size={16} aria-hidden="true" /> Sign out
                </button>
              </div>
            </details>
          </div>
        </header>
        <main id="main" tabIndex={-1} ref={main} className="console-main">
          <Outlet />
        </main>
      </div>
      <dialog ref={navigation} className="modal" aria-label="Navigation">
        <div className="mb-4 flex items-center justify-between">
          <Brand />
          <button
            type="button"
            className="control"
            aria-label="Close navigation"
            onClick={() => navigation.current?.close()}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        {nav}
      </dialog>
      <dialog ref={command} className="modal" aria-labelledby="command-title">
        <div className="mb-5 flex items-center justify-between">
          <h2 id="command-title" className="text-lg font-bold">
            Command palette
          </h2>
          <button
            type="button"
            className="control"
            aria-label="Close command palette"
            onClick={() => command.current?.close()}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            const query = String(new FormData(event.currentTarget).get("search") ?? "");
            command.current?.close();
            navigate(`/scans?${new URLSearchParams({ q: query })}`);
          }}
        >
          <input
            name="search"
            aria-label="Search scans"
            className="min-w-0 flex-1 rounded border border-rule bg-sheet px-3"
            placeholder="Search scans…"
          />
          <button className="control">Search</button>
        </form>
        <div className="mt-4 grid gap-2">
          <Link
            className="control justify-start"
            to="/scans#new-scan"
            onClick={() => command.current?.close()}
          >
            <Plus size={16} aria-hidden="true" /> New scan
          </Link>
          <button type="button" className="control justify-start" onClick={toggleTheme}>
            <ThemeIcon size={16} aria-hidden="true" /> Change theme
          </button>
          <button
            type="button"
            className="control justify-start"
            onClick={() => {
              command.current?.close();
              signOut();
            }}
          >
            <LogOut size={16} aria-hidden="true" /> Sign out
          </button>
        </div>
      </dialog>
    </div>
  );
}
