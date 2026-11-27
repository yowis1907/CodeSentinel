import { Check, CircleAlert, ShieldCheck } from "lucide-react";
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";

type Notice = { message: string; tone: "success" | "error"; drawer: boolean; exiting?: boolean; id: number };

const UI = createContext({
  theme: "dark",
  notice: null as Notice | null,
  toggleTheme: () => {},
  toast: (message: string, tone?: Notice["tone"]): void => {
    void message;
    void tone;
  },
});

export function ConsoleUI({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState(() =>
    localStorage.getItem("cs-theme") === "light" ? "light" : "dark",
  );
  const [notice, setNotice] = useState<Notice | null>(null);
  const noticeId = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("cs-theme", theme);
  }, [theme]);
  useEffect(() => () => clearTimeout(timer.current), []);
  return (
    <UI.Provider
      value={{
        theme,
        notice,
        toggleTheme: () => setTheme((value) => (value === "dark" ? "light" : "dark")),
        toast: (message, tone = "success") => {
          clearTimeout(timer.current);
          setNotice({ message, tone, id: ++noticeId.current, drawer: Boolean(document.querySelector("dialog.sheet[open]")) });
          timer.current = setTimeout(() => {
            if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
              setNotice(null);
              return;
            }
            setNotice((current) => current && { ...current, exiting: true });
            timer.current = setTimeout(() => setNotice(null), 150);
          }, 4000);
        },
      }}
    >
      {children}
      <ToastRegion />
    </UI.Provider>
  );
}

export const useConsole = () => useContext(UI);

export function ToastRegion({ drawer = false }: { drawer?: boolean }) {
  const { notice } = useConsole();
  const Icon = notice?.tone === "error" ? CircleAlert : Check;
  return <div aria-live="polite" aria-atomic="true" className="toast">
    {notice?.drawer === drawer && <div key={notice.id} className={"card flex items-center gap-3 " + (notice.exiting ? "toast-exit" : "toast-enter")}>
      <Icon size={18} className={notice.tone === "error" ? "text-fail" : "text-ok"} aria-hidden="true" />
      {notice.message}
    </div>}
  </div>;
}

export function Brand() {
  return (
    <span className="brand">
      <span className="brand-mark">
        <ShieldCheck size={22} aria-hidden="true" />
      </span>
      CodeSentinel
    </span>
  );
}

export function Skeleton({ label }: { label: string }) {
  return (
    <div role="status" className="card grid gap-4">
      <span className="sr-only">{label}</span>
      {Array.from({ length: 4 }, (_, index) => (
        <div key={index} aria-hidden="true" className="skeleton" />
      ))}
    </div>
  );
}

export function Retry({ children, retry }: { children: ReactNode; retry: () => void }) {
  return (
    <div className="card flex flex-wrap items-center justify-between gap-3">
      <p role="alert" className="text-fail">
        {children}
      </p>
      <button type="button" className="control" onClick={retry}>
        Try again
      </button>
    </div>
  );
}
