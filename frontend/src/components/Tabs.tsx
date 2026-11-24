import { type KeyboardEvent, type ReactNode, useId, useRef } from "react";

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

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const index = tabs.findIndex((t) => t.id === active);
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
      onChange(tab.id);
      refs.current[tab.id]?.focus();
    }
  }

  return (
    <div>
      <div role="tablist" aria-label="Scan results" onKeyDown={onKeyDown} className="flex gap-6 border-b border-rule">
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
              onClick={() => onChange(tab.id)}
              className={`-mb-px border-b-2 py-2 text-sm ${
                selected ? "border-accent font-semibold text-ink" : "border-transparent text-muted hover:text-ink"
              }`}
            >
              {tab.label}
              {tab.count !== undefined && <span className="ml-1.5 tabular-nums text-muted">{tab.count}</span>}
            </button>
          );
        })}
      </div>
      <div id={`${base}-panel`} role="tabpanel" aria-labelledby={`${base}-tab-${active}`} className="pt-6">
        {children}
      </div>
    </div>
  );
}
