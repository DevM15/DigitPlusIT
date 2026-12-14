"use client";

import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { formatUtcTimestamp } from "@/lib/formatters";
import TrafficComparisonChart from "./TrafficComparisonChart";

function formatGB(bytes) {
  if (typeof bytes !== "number" || Number.isNaN(bytes)) return "—";
  return `${(bytes / 1_000_000_000).toFixed(3)} GB`;
}

export default function SleepingSuspects({ sleeping, selectedCell, onSelectCell, globalSearch = "" }) {
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("duration");

  const mergedByCell = useMemo(() => {
    if (!Array.isArray(sleeping)) return [];
    const map = new Map();
    for (const s of sleeping) {
      const existing = map.get(s.cell_id);
      if (!existing) {
        map.set(s.cell_id, {
          cell_id: s.cell_id,
          site_id: s.site_id,
          windows: [{ start: s.start, end: s.end, duration_minutes: s.duration_minutes }],
          duration_minutes: s.duration_minutes ?? 0,
          day1_volume: s.day1_volume ?? 0,
          day2_volume: s.day2_volume ?? 0,
          day1_series: [...(s.day1_series || [])],
          day2_series: [...(s.day2_series || [])],
        });
      } else {
        existing.windows.push({ start: s.start, end: s.end, duration_minutes: s.duration_minutes });
        existing.duration_minutes += s.duration_minutes ?? 0;
        existing.day1_volume += s.day1_volume ?? 0;
        existing.day2_volume += s.day2_volume ?? 0;
        existing.day1_series.push(...(s.day1_series || []));
        existing.day2_series.push(...(s.day2_series || []));
      }
    }
    return Array.from(map.values()).map((item) => ({
      ...item,
      traffic_ratio: item.day1_volume > 0 ? item.day2_volume / item.day1_volume : 0,
      low_confidence: item.duration_minutes <= 30 || item.day1_volume < 50_000_000,
    }));
  }, [sleeping]);

  const filtered = useMemo(() => {
    const q = (search || globalSearch).trim().toLowerCase();
    return mergedByCell
      .filter((s) => {
        if (!q) return true;
        return (
          s.cell_id?.toLowerCase().includes(q) ||
          s.site_id?.toLowerCase().includes(q)
        );
      })
      .sort((a, b) => {
        if (sortBy === "reduction") {
          return (a.traffic_ratio ?? 1) - (b.traffic_ratio ?? 1);
        }
        return (b.duration_minutes ?? 0) - (a.duration_minutes ?? 0);
      });
  }, [mergedByCell, search, globalSearch, sortBy]);

  return (
    <section id="sleeping" className="flex h-full flex-col rounded-[12px] border border-[#e6e3dc] bg-white">
      <div className="flex flex-col gap-3 border-b border-[#e6e3dc] px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="font-serif-editorial text-lg font-normal text-[#1f2430]">
            Sleeping-cell suspects
          </h2>
          <p className="text-xs text-[#6b7180]">
            {filtered.length} suspect cells (Day 2 &lt; 5% of Day 1 for ≥ 30 min)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            aria-label="Sort sleeping suspects"
            className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs text-slate-700 focus:border-slate-500 focus:outline-none"
          >
            <option value="duration">Sort by Duration</option>
            <option value="reduction">Sort by Traffic Reduction</option>
          </select>

          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search cell or site..."
              aria-label="Search sleeping suspects"
              className="rounded border border-slate-300 py-1 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
            />
          </div>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-500">
          No sleeping-cell suspects detected.
        </div>
      ) : (
        <div className="grid flex-1 min-h-0 gap-4 overflow-auto p-4 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((s) => {
            const reductionPct = ((1 - (s.traffic_ratio ?? 0)) * 100).toFixed(1);
            const isSelected = selectedCell === s.cell_id;
            return (
              <div
                key={s.cell_id}
                onClick={() => onSelectCell?.(s.cell_id)}
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelectCell?.(s.cell_id);
                  }
                }}
                className={`cursor-pointer rounded border p-3.5 transition-colors focus:outline-none focus:ring-2 focus:ring-slate-500 ${
                  isSelected
                    ? "border-sky-600 bg-sky-50/40"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-mono text-sm font-semibold text-slate-900">
                      {s.cell_id}
                    </div>
                    <div className="text-xs text-slate-500">
                      Site {s.site_id} · {s.windows.length} {s.windows.length === 1 ? "window" : "windows"}
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1">
                    <span className="rounded bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800 ring-1 ring-inset ring-amber-200">
                      -{reductionPct}% traffic
                    </span>
                    {s.low_confidence && (
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-600">
                        Low confidence
                      </span>
                    )}
                  </div>
                </div>

                <div className="mt-2.5 grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-slate-600">
                  <div>
                    <span className="font-medium text-slate-700">Total Duration:</span>{" "}
                    {s.duration_minutes}m
                  </div>
                  <div>
                    <span className="font-medium text-slate-700">Day 1:</span>{" "}
                    {formatGB(s.day1_volume)}
                  </div>
                  <div className="col-span-2 space-y-0.5 font-mono text-[11px] text-slate-500">
                    {s.windows.map((w, i) => (
                      <div key={i}>
                        {formatUtcTimestamp(w.start)} → {formatUtcTimestamp(w.end)}
                      </div>
                    ))}
                  </div>
                  <div>
                    <span className="font-medium text-slate-700">Day 2:</span>{" "}
                    {formatGB(s.day2_volume)}
                  </div>
                </div>

                <div className="mt-3">
                  <TrafficComparisonChart
                    day1Series={s.day1_series}
                    day2Series={s.day2_series}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
