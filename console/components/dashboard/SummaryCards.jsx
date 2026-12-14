"use client";

import { formatNumber } from "@/lib/formatters";

export default function SummaryCards({ summary }) {
  if (!summary) return null;

  const cards = [
    { label: "Total Traffic", value: `${summary.total_traffic_gb?.toFixed(2) ?? "—"} GB` },
    { label: "Rows Processed", value: formatNumber(summary.rows_read) },
    { label: "Duplicate Rows", value: formatNumber(summary.duplicates_removed) },
    { label: "Mean PRB", value: `${summary.mean_prb?.toFixed(2) ?? "—"} %` },
    { label: "Total Incidents", value: formatNumber(summary.total_incidents) },
    { label: "Planned Incidents", value: formatNumber(summary.planned_incidents) },
    { label: "Unplanned Incidents", value: formatNumber(summary.unplanned_incidents), accent: "text-red-700" },
    { label: "Sleeping Suspects", value: formatNumber(summary.sleeping_suspects), accent: "text-amber-700" },
  ];

  return (
    <section aria-label="Network summary metrics">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
        {cards.map((c) => (
          <div
            key={c.label}
            className="rounded border border-slate-200 bg-white px-3.5 py-3"
          >
            <div className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
              {c.label}
            </div>
            <div className={`mt-1 text-lg font-semibold tabular-nums ${c.accent || "text-slate-900"}`}>
              {c.value}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
