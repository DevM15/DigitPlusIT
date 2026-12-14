"use client";

import { RefreshCw, Radio } from "lucide-react";
import { formatUtcTimestamp } from "@/lib/formatters";

export default function DashboardHeader({ summary, onRefresh, loading }) {
  return (
    <header className="flex flex-col gap-3 border-b border-slate-200 bg-white px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 rounded bg-slate-900 p-2 text-white">
          <Radio className="h-5 w-5" aria-hidden="true" />
        </div>
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Cell Network Console
          </h1>
          <p className="text-sm text-slate-600">
            Network health and performance monitoring
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
        {summary?.dataset_start && summary?.dataset_end && (
          <div>
            <span className="font-medium text-slate-700">Window:</span>{" "}
            {formatUtcTimestamp(summary.dataset_start)} –{" "}
            {formatUtcTimestamp(summary.dataset_end)}
          </div>
        )}
        {summary?.generated_at && (
          <div>
            <span className="font-medium text-slate-700">Generated:</span>{" "}
            {formatUtcTimestamp(summary.generated_at)}
          </div>
        )}
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          aria-label="Reload dashboard data"
          className="inline-flex items-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-slate-500 disabled:opacity-50"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          Reload
        </button>
      </div>
    </header>
  );
}
