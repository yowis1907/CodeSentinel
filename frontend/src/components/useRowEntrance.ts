import { useLayoutEffect, useRef } from "react";

export function useRowEntrance(key: string, ready: boolean) {
  const ref = useRef<HTMLTableSectionElement>(null);
  useLayoutEffect(() => {
    if (!ready || !window.matchMedia?.("(prefers-reduced-motion: no-preference)").matches) return;
    const rows = ref.current?.querySelectorAll<HTMLTableRowElement>("tr:not(:has(th))");
    const duration = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--normal"));
    const animations = Array.from(rows ?? []).slice(0, 10).map((row, index) =>
      row.animate(
        [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "translateY(0)" }],
        { duration, delay: index * 35, easing: "ease-out", fill: "backwards" },
      ),
    );
    return () => animations.forEach((animation) => animation.cancel());
  }, [key, ready]);
  return ref;
}
