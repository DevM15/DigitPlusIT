"use client";

import { useState } from "react";
import { formatMB } from "@/lib/formatters";

export default function TrafficComparisonChart({ day1Series = [], day2Series = [] }) {
  const [hoverIdx, setHoverIdx] = useState(null);

  const count = Math.max(day1Series.length, day2Series.length);
  if (count === 0) {
    return (
      <div className="flex h-32 items-center justify-center rounded border border-dashed border-slate-200 text-xs text-slate-400">
        No traffic series available
      </div>
    );
  }

  const W = 320;
  const H = 110;
  const PAD = 12;
  const allVals = [...day1Series, ...day2Series].filter((v) => typeof v === "number");
  const maxVal = Math.max(1, ...allVals);

  const toPoints = (series) =>
    series
      .map((v, i) => {
        const x = PAD + (count === 1 ? (W - 2 * PAD) / 2 : (i / (count - 1)) * (W - 2 * PAD));
        const y = H - PAD - (v / maxVal) * (H - 2 * PAD);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-[11px] text-slate-600">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-0.5 w-3 bg-slate-700" /> Day 1
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-0.5 w-3 bg-amber-600" /> Day 2
          </span>
        </div>
        {hoverIdx !== null && (
          <span className="font-mono text-[10px] text-slate-700">
            Slot {hoverIdx + 1}: {formatMB(day1Series[hoverIdx])} vs {formatMB(day2Series[hoverIdx])}
          </span>
        )}
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="h-28 w-full rounded border border-slate-100 bg-slate-50"
        role="img"
        aria-label="Day 1 vs Day 2 traffic comparison"
      >
        <polyline
          fill="none"
          stroke="#334155"
          strokeWidth="1.75"
          points={toPoints(day1Series)}
        />
        <polyline
          fill="none"
          stroke="#d97706"
          strokeWidth="1.75"
          points={toPoints(day2Series)}
        />
        {Array.from({ length: count }).map((_, i) => {
          const x = PAD + (count === 1 ? (W - 2 * PAD) / 2 : (i / (count - 1)) * (W - 2 * PAD));
          return (
            <rect
              key={i}
              x={x - 6}
              y={0}
              width={12}
              height={H}
              fill="transparent"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
            />
          );
        })}
      </svg>
    </div>
  );
}
