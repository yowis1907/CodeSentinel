import { useEffect, useState } from "react";

export function CountUp({ value, decimals = 0 }: { value: number; decimals?: number }) {
  return <AnimatedNumber key={value} value={value} decimals={decimals} />;
}

function AnimatedNumber({ value, decimals }: { value: number; decimals: number }) {
  const [motion, setMotion] = useState(() => window.matchMedia?.("(prefers-reduced-motion: no-preference)").matches ?? false);
  const [progress, setProgress] = useState(0);
  useEffect(() => {
    const media = window.matchMedia?.("(prefers-reduced-motion: no-preference)");
    if (!media) return;
    const change = () => setMotion(media.matches);
    media.addEventListener("change", change);
    return () => media.removeEventListener("change", change);
  }, []);
  useEffect(() => {
    if (!motion || value === 0) return;
    let frame: number;
    const start = performance.now();
    function tick(now: number) {
      const elapsed = Math.min(1, Math.max(0, (now - start) / 500));
      setProgress(1 - (1 - elapsed) ** 3);
      if (elapsed < 1) frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [motion, value]);
  const final = value.toFixed(decimals);
  if (!motion || progress === 1 || value === 0) return <>{final}</>;
  return (
    <>
      <span className="sr-only">{final}</span>
      <span aria-hidden="true">{(value * progress).toFixed(decimals)}</span>
    </>
  );
}
