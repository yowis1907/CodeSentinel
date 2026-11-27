import { useId, useState } from "react";
import { Link } from "react-router";
import { formatDate } from "../lib/text";

type Point = { id: string; date: string; score: number };

export function RiskTrend({ points }: { points: Point[] }) {
  const id = useId();
  const [hovered, setHovered] = useState<string>();
  const [focused, setFocused] = useState<string>();
  if (points.length < 2) {
    return <p className="mt-4 text-sm text-muted">Run at least two scans with risk scores for this repository to see a trend.</p>;
  }

  const reading = ({ date, score }: Point) => formatDate(date) + " ? Risk " + score.toFixed(1) + " out of 100";
  const current = points.find((point) => point.id === (focused ?? hovered));
  const plotted = points.map((point, i) => ({
    ...point,
    x: 42 + i * 324 / (points.length - 1),
    y: 18 + (100 - point.score) * 1.25,
  }));

  return (
    <figure className="mt-3 min-w-0">
      <figcaption id={id + "-title"} className="sr-only">Risk trend over {points.length} scans</figcaption>
      <p id={id + "-summary"} className="sr-only">{points.map(reading).join(". ")}.</p>
      <svg viewBox="0 0 390 170" role="group" aria-labelledby={id + "-title"} aria-describedby={id + "-summary"} className="risk-trend">
        {[0, 25, 50, 75, 100].map((tick) => {
          const y = 18 + (100 - tick) * 1.25;
          return <g key={tick} aria-hidden="true">
            <line x1="42" x2="366" y1={y} y2={y} className="trend-grid" />
            <text x="34" y={y} textAnchor="end" dominantBaseline="middle">{tick}</text>
          </g>;
        })}
        <path d="M42 18V143H366" className="trend-axis" aria-hidden="true" />
        <text x="42" y="163" aria-hidden="true">Oldest scan</text>
        <text x="366" y="163" textAnchor="end" aria-hidden="true">Latest scan</text>
        <polyline points={plotted.map(({ x, y }) => x + "," + y).join(" ")} className="trend-line" aria-hidden="true" />
        {plotted.map((point) => (
          <Link key={point.id} to={"/scans/" + point.id} aria-label={reading(point)}
            className="trend-point"
            onPointerEnter={() => setHovered(point.id)} onPointerLeave={() => setHovered(undefined)}
            onFocus={() => setFocused(point.id)} onBlur={() => setFocused(undefined)}>
            <circle cx={point.x} cy={point.y} r="13" fill="transparent" />
            <circle cx={point.x} cy={point.y} r="4.5" className="trend-dot" />
          </Link>
        ))}
      </svg>
      <div className="trend-readout">
        {current ? <span role="tooltip">{reading(current)}</span> : <span>Hover or focus a point to see its score.</span>}
      </div>
    </figure>
  );
}
