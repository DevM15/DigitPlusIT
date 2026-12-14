"use client";

import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { formatMB, formatUtcTimestamp } from "@/lib/formatters";
import TrafficComparisonChart from "./TrafficComparisonChart";

export default function SleepingSuspects({ sleeping, selectedCell, onSelectCell }) {
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("duration");

  const filtered = useMemo(() => {
    if (!Array.isArray(sleeping)) return [];
    const q = search.trim().toLowerCase();
    return sleeping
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
  }, [sleeping, search, sortBy]);

  return (
    <section className="rounded border border-slate-200 bg-white">
      <div className="flex flex-col gap-3 border-b border-slate-200 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-base font-semibold text-slate-900">
            Sleeping-Cell Suspects
          </h2>
          <p className="text-xs text-slate-500">
            {filtered.length} qualifying sequences (Day 2 &lt; 5% of Day 1 for ≥ 30 min)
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
        <div className="grid gap-4 p-4 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((s, idx) => {
            const reductionPct = ((1 - (s.traffic_ratio ?? 0)) * 100).toFixed(1);
            const isSelected = selectedCell === s.cell_id;
            return (
              <div
                key={`${s.cell_id}-${s.start}-${idx}`}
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
                    <div className="text-xs text-slate-500">Site {s.site_id}</div>
                  </div>
                  <span className="rounded bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800 ring-1 ring-inset ring-amber-200">
                    -{reductionPct}% traffic
                  </span>
                </div>

                <div className="mt-2.5 grid grid-cols-2 gap-x-3 gap-y-1 text-xs text-slate-600">
                  <div>
                    <span className="font-medium text-slate-700">Duration:</span>{" "}
                    {s.duration_minutes}m
                  </div>
                  <div>
                    <span className="font-medium text-slate-700">Day 1:</span>{" "}
                    {formatMB(s.day1_volume)}
                  </div>
                  <div className="col-span-2 font-mono text-[11px] text-slate-500">
                    {formatUtcTimestamp(s.start)} → {formatUtcTimestamp(s.end)}
                  </div>
                  <div>
                    <span className="font-medium text-slate-700">Day 2:</span>{" "}
                    {formatMB(s.day2_volume)}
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
