import { type KeyboardEvent, type ReactNode, useId, useLayoutEffect, useRef } from "react";

import { CountUp } from "./CountUp";

export interface TabSpec {
  id: string;
  label: string;
  count?: number;
}

/** WAI-ARIA tabs with roving tabindex and arrow-key navigation. */
export function Tabs({
  tabs,
  active,
  onChange,
  children,
}: {
  tabs: TabSpec[];
  active: string;
  onChange: (id: string) => void;
  children: ReactNode;
}) {
  const base = useId();
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});

  const indicator = useRef<HTMLSpanElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const pending = useRef<{ id: string; finish: () => void } | null>(null);

  useLayoutEffect(() => {
    if (pending.current?.id === active) pending.current.finish();
    const button = refs.current[active];
    const marker = indicator.current;
    if (!button || !marker || !list.current) return;
    const update = () => {
      marker.style.transform =
        "translate(" + button.offsetLeft + "px," + button.offsetTop + "px) " +
        "scale(" + button.offsetWidth / 100 + "," + button.offsetHeight / 36 + ")";
    };
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(list.current);
    for (const tab of Object.values(refs.current)) if (tab) observer.observe(tab);
    return () => observer.disconnect();
  }, [active, tabs.length]);

  function select(id: string) {
    if (id === active && !pending.current) return;
    if (document.startViewTransition && window.matchMedia?.("(prefers-reduced-motion: no-preference)").matches) {
      document.startViewTransition(() => new Promise<void>((resolve) => {
        pending.current?.finish();
        // The router schedules the update. Wait for the new panel to commit before capture.
        const timeout = window.setTimeout(finish, 350);
        function finish() {
          window.clearTimeout(timeout);
          pending.current = null;
          resolve();
        }
        pending.current = { id, finish };
        onChange(id);
      }));
    } else {
      onChange(id);
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const focused = tabs.findIndex((tab) => refs.current[tab.id] === event.target);
    const index = focused < 0 ? tabs.findIndex((tab) => tab.id === active) : focused;
    const moves: Record<string, number> = {
      ArrowRight: (index + 1) % tabs.length,
      ArrowLeft: (index - 1 + tabs.length) % tabs.length,
      Home: 0,
      End: tabs.length - 1,
    };
    const next = moves[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const tab = tabs[next];
    if (tab) {
      select(tab.id);
      refs.current[tab.id]?.focus();
    }
  }

  return (
    <div>
      <div role="tablist" aria-label="Scan results" onKeyDown={onKeyDown} ref={list} className="relative flex flex-wrap gap-2 rounded-xl border border-rule bg-panel p-2">
        <span ref={indicator} className="tab-indicator" aria-hidden="true" />
        {tabs.map((tab) => {
          const selected = tab.id === active;
          return (
            <button
              key={tab.id}
              ref={(el) => {
                refs.current[tab.id] = el;
              }}
              id={`${base}-tab-${tab.id}`}
              role="tab"
              type="button"
              aria-selected={selected}
              aria-controls={`${base}-panel`}
              tabIndex={selected ? 0 : -1}
              onClick={() => select(tab.id)}
              className={`relative rounded-lg border border-transparent px-3 py-2 text-sm ${
                selected ? "font-semibold text-ink" : "text-muted hover:text-ink"
              }`}
            >
              {tab.label}
              {tab.count !== undefined && <span className="ml-1.5 tabular-nums text-muted"><CountUp value={tab.count} /></span>}
            </button>
          );
        })}
      </div>
      <div id={`${base}-panel`} role="tabpanel" aria-labelledby={`${base}-tab-${active}`} className="tab-panel pt-6">
        <div key={active} className="tab-content">{children}</div>
      </div>
    </div>
  );
}
