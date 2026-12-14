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
  const H = 120;
  const PAD_L = 34;
  const PAD_R = 10;
  const PAD_T = 10;
  const PAD_B = 22;
  const plotW = W - PAD_L - PAD_R;
  const plotH = H - PAD_T - PAD_B;

  const allVals = [...day1Series, ...day2Series].filter((v) => typeof v === "number");
  const maxVal = Math.max(1, ...allVals);
  const maxMB = (maxVal / 1_000_000).toFixed(1);

  const toPoints = (series) =>
    series
      .map((v, i) => {
        const x = PAD_L + (count === 1 ? plotW / 2 : (i / (count - 1)) * plotW);
        const y = PAD_T + plotH - (v / maxVal) * plotH;
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      })
      .join(" ");

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-[11px] text-slate-600">
        <div className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-0.5 w-3 bg-[#999999]" /> Day 1
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-0.5 w-3 bg-[#d92d20]" /> Day 2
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
        className="h-32 w-full rounded border border-slate-100 bg-slate-50"
        role="img"
        aria-label="Day 1 vs Day 2 traffic comparison"
      >
        {/* Axes */}
        <line x1={PAD_L} y1={PAD_T} x2={PAD_L} y2={PAD_T + plotH} stroke="#cbd5e1" strokeWidth="1" />
        <line x1={PAD_L} y1={PAD_T + plotH} x2={W - PAD_R} y2={PAD_T + plotH} stroke="#cbd5e1" strokeWidth="1" />

        {/* Y-axis labels */}
        <text x={PAD_L - 4} y={PAD_T + 7} textAnchor="end" fontSize="8" fill="#64748b">
          {maxMB}M
        </text>
        <text x={PAD_L - 4} y={PAD_T + plotH} textAnchor="end" fontSize="8" fill="#64748b">
          0
        </text>

        {/* X-axis label */}
        <text x={PAD_L + plotW / 2} y={H - 5} textAnchor="middle" fontSize="8" fill="#64748b">
          5-min slots (1–{count})
        </text>

        <polyline
          fill="none"
          stroke="#999999"
          strokeWidth="1.75"
          points={toPoints(day1Series)}
        />
        <polyline
          fill="none"
          stroke="#d92d20"
          strokeWidth="1.75"
          points={toPoints(day2Series)}
        />
        {Array.from({ length: count }).map((_, i) => {
          const x = PAD_L + (count === 1 ? plotW / 2 : (i / (count - 1)) * plotW);
          return (
            <rect
              key={i}
              x={x - 5}
              y={0}
              width={10}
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
