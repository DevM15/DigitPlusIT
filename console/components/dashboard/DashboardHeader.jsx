"use client";

import { RefreshCw, Search } from "lucide-react";
import { formatDurationMinutes, formatIstTimestamp, getDurationMinutes } from "@/lib/formatters";

export default function DashboardHeader({
  summary,
  incidents,
  sleeping,
  globalSearch,
  onGlobalSearchChange,
  onRefresh,
  loading,
}) {
  const unplanned = Array.isArray(incidents) ? incidents.filter((i) => !i.planned) : [];
  const longest = unplanned.reduce((best, cur) => {
    if (!best) return cur;
    return getDurationMinutes(cur.start, cur.end) > getDurationMinutes(best.start, best.end)
      ? cur
      : best;
  }, null);
  const sleepingCells = Array.isArray(sleeping)
    ? Array.from(new Set(sleeping.map((s) => s.cell_id)))
    : [];

  return (
    <header className="border-b border-[#e6e3dc] bg-[#f7f6f2] px-4 py-3 sm:px-6">
      <div className="mx-auto flex max-w-[1320px] flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="font-serif-editorial text-2xl font-normal tracking-tight text-[#1f2430]">
            NOC shift console
          </h1>
          <p className="mt-0.5 text-xs text-[#6b7180]">
            {summary?.dataset_start && summary?.dataset_end
              ? `Data from ${formatIstTimestamp(summary.dataset_start)} to ${formatIstTimestamp(summary.dataset_end)}.`
              : "Network health and performance monitoring"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-2 h-3.5 w-3.5 text-[#6b7180]"
              aria-hidden="true"
            />
            <input
              type="search"
              value={globalSearch}
              onChange={(e) => onGlobalSearchChange?.(e.target.value)}
              placeholder="Find a site or cell, e.g. MH4947"
              aria-label="Find a site or cell"
              className="w-64 max-w-full rounded-full border border-[#e6e3dc] bg-white py-1.5 pl-8 pr-3.5 text-xs text-[#1f2430] placeholder:text-[#6b7180] focus:border-[#2f4b7c] focus:outline-none"
            />
          </div>

          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            aria-label="Reload dashboard data"
            className="inline-flex items-center gap-1.5 rounded-full border border-[#e6e3dc] bg-white px-3 py-1.5 text-xs font-medium text-[#1f2430] hover:bg-[#f7f6f2] focus:outline-none focus:ring-2 focus:ring-[#2f4b7c] disabled:opacity-50"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            Reload
          </button>
        </div>
      </div>

      {(incidents || sleeping) && (
        <div className="mx-auto mt-2 max-w-[1320px] rounded-lg border border-[#e6e3dc] bg-white px-3 py-1.5 text-xs text-[#6b7180]">
          <span className="font-semibold text-[#1f2430]">Last night:</span>{" "}
          <span className="font-medium text-[#d92d20]">{unplanned.length} unplanned incidents</span>
          {longest && (
            <>
              {" "}
              (longest:{" "}
              <span className="font-mono font-medium text-[#1f2430]">{longest.site_id}</span>{" "}
              {formatDurationMinutes(longest.start, longest.end)})
            </>
          )}
          {" · "}
          <span className="font-medium text-[#7b2cbf]">
            {sleepingCells.length} sleeping {sleepingCells.length === 1 ? "cell" : "cells"}
          </span>
          {sleepingCells.length > 0 && (
            <span className="font-mono text-[#6b7180]"> ({sleepingCells.join(", ")})</span>
          )}
        </div>
      )}
    </header>
  );
}
