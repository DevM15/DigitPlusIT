"use client";

import { formatNumber } from "@/lib/formatters";

export default function SummaryCards({ summary }) {
  if (!summary) return null;

  const hasDuplicates = typeof summary.duplicates_removed === "number" && summary.duplicates_removed > 0;

  const trafficCards = [
    { label: "Total Traffic", value: `${summary.total_traffic_gb?.toFixed(2) ?? "—"} GB` },
    { label: "Clean Readings", value: formatNumber(summary.clean_readings ?? summary.rows_read) },
    ...(hasDuplicates
      ? [{ label: "Duplicate Rows", value: formatNumber(summary.duplicates_removed) }]
      : []),
    { label: "Mean PRB", value: `${summary.mean_prb?.toFixed(2) ?? "—"} %` },
  ];

  const incidentCards = [
    { label: "Total Incidents", value: formatNumber(summary.total_incidents) },
    { label: "Planned", value: formatNumber(summary.planned_incidents) },
    { label: "Unplanned", value: formatNumber(summary.unplanned_incidents), accent: "text-[#d92d20]" },
  ];

  return (
    <section id="summary" aria-label="Network summary metrics" className="grid gap-3 lg:grid-cols-12">
      <div className="rounded-[10px] border border-[#e6e3dc] bg-white p-3 lg:col-span-6">
        <div className="mb-1.5 text-[11px] font-medium text-[#6b7180]">
          Traffic &amp; Utilization
        </div>
        <div className={`grid gap-3 ${hasDuplicates ? "grid-cols-2 sm:grid-cols-4" : "grid-cols-3"}`}>
          {trafficCards.map((c) => (
            <div key={c.label}>
              <div className="text-[11px] text-[#6b7180]">{c.label}</div>
              <div className="font-serif-editorial mt-0.5 text-xl tabular-nums text-[#1f2430]">
                {c.value}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-[10px] border border-[#e6e3dc] bg-white p-3 lg:col-span-4">
        <div className="mb-1.5 flex items-center justify-between">
          <span className="text-[11px] font-medium text-[#6b7180]">Incidents</span>
          <span className="rounded bg-[#f7f6f2] px-1.5 py-0.5 text-[10px] font-medium text-[#6b7180]">
            Rule: 3+ down intervals
          </span>
        </div>
        <div className="grid grid-cols-3 gap-3">
          {incidentCards.map((c) => (
            <div key={c.label}>
              <div className="text-[11px] text-[#6b7180]">{c.label}</div>
              <div className={`font-serif-editorial mt-0.5 text-xl tabular-nums ${c.accent || "text-[#1f2430]"}`}>
                {c.value}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-[10px] border border-[#e6e3dc] bg-white p-3 lg:col-span-2">
        <div className="mb-1.5 text-[11px] font-medium text-[#6b7180]">Sleeping</div>
        <div>
          <div className="text-[11px] text-[#6b7180]">Sleeping Suspects</div>
          <div className="font-serif-editorial mt-0.5 text-xl tabular-nums text-[#7b2cbf]">
            {formatNumber(summary.sleeping_suspects)}
          </div>
        </div>
      </div>
    </section>
  );
}
