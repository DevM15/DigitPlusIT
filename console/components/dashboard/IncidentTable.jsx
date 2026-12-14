"use client";

import { useMemo, useState } from "react";
import { ArrowUpDown, ChevronDown, ChevronRight, Search } from "lucide-react";
import { formatDurationMinutes, formatUtcTimestamp, getDurationMinutes } from "@/lib/formatters";

export default function IncidentTable({ incidents, onSelectCell, globalSearch = "" }) {
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState("default");
  const [sortDir, setSortDir] = useState("desc");
  const [expandedIdx, setExpandedIdx] = useState(null);

  const filtered = useMemo(() => {
    if (!Array.isArray(incidents)) return [];
    const q = (search || globalSearch).trim().toLowerCase();
    return incidents
      .filter((inc) => {
        if (filter === "planned" && !inc.planned) return false;
        if (filter === "unplanned" && inc.planned) return false;
        if (!q) return true;
        return (
          inc.site_id?.toLowerCase().includes(q) ||
          inc.ticket?.toLowerCase().includes(q) ||
          inc.cells?.some((c) => c.toLowerCase().includes(q))
        );
      })
      .sort((a, b) => {
        if (sortBy === "default") {
          if (a.planned !== b.planned) return a.planned ? 1 : -1;
          const durDiff = getDurationMinutes(b.start, b.end) - getDurationMinutes(a.start, a.end);
          if (durDiff !== 0) return durDiff;
          return new Date(a.start) - new Date(b.start);
        }
        const cmp =
          sortBy === "duration"
            ? getDurationMinutes(a.start, a.end) - getDurationMinutes(b.start, b.end)
            : new Date(a.start) - new Date(b.start);
        return sortDir === "asc" ? cmp : -cmp;
      });
  }, [incidents, filter, search, globalSearch, sortBy, sortDir]);

  const toggleSort = (field) => {
    if (sortBy === field) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(field);
      setSortDir("asc");
    }
  };

  return (
    <section id="incidents" className="flex h-full flex-col rounded-[12px] border border-[#e6e3dc] bg-white">
      <div className="flex flex-col gap-3 border-b border-[#e6e3dc] px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="font-serif-editorial text-lg font-normal text-[#1f2430]">Incidents</h2>
          <p className="text-xs text-[#6b7180]">
            Showing {filtered.length} of {incidents?.length ?? 0} incidents
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded border border-slate-300 bg-slate-50 p-0.5 text-xs" role="group" aria-label="Filter incidents by type">
            {["all", "planned", "unplanned"].map((opt) => (
              <button
                key={opt}
                type="button"
                onClick={() => setFilter(opt)}
                className={`rounded px-2.5 py-1 capitalize focus:outline-none focus:ring-2 focus:ring-slate-500 ${
                  filter === opt
                    ? "bg-slate-900 font-medium text-white"
                    : "text-slate-700 hover:bg-slate-200"
                }`}
              >
                {opt}
              </button>
            ))}
          </div>

          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search site, cell, ticket..."
              aria-label="Search incidents"
              className="rounded border border-slate-300 py-1 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-slate-500 focus:outline-none"
            />
          </div>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="p-8 text-center text-sm text-slate-500">
          No incidents match the current filter.
        </div>
      ) : (
        <div className="flex-1 min-h-0 overflow-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-600">
              <tr>
                <th className="w-8 px-3 py-2.5" />
                <th className="px-3 py-2.5">Site ID</th>
                <th className="px-3 py-2.5">Affected Cells</th>
                <th className="px-3 py-2.5">
                  <button
                    type="button"
                    onClick={() => toggleSort("start")}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    Start Time <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-2.5">End Time</th>
                <th className="px-3 py-2.5">
                  <button
                    type="button"
                    onClick={() => toggleSort("duration")}
                    className="inline-flex items-center gap-1 hover:text-slate-900"
                  >
                    Duration <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th className="px-3 py-2.5">Type</th>
                <th className="px-3 py-2.5">Ticket</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {filtered.map((inc, idx) => {
                const isOpen = expandedIdx === idx;
                return (
                  <FragmentRow
                    key={`${inc.site_id}-${inc.start}-${idx}`}
                    inc={inc}
                    isOpen={isOpen}
                    onToggle={() => {
                      setExpandedIdx(isOpen ? null : idx);
                      if (!isOpen && inc.cells?.length) {
                        onSelectCell?.(inc.cells[0]);
                      }
                    }}
                  />
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function FragmentRow({ inc, isOpen, onToggle }) {
  return (
    <>
      <tr
        onClick={onToggle}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onToggle();
          }
        }}
        className="cursor-pointer hover:bg-slate-50 focus:bg-slate-50 focus:outline-none"
      >
        <td className="px-3 py-2.5 text-slate-400">
          {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        </td>
        <td className="px-3 py-2.5 font-mono font-medium text-slate-900">{inc.site_id}</td>
        <td className="px-3 py-2.5">
          <div className="flex flex-wrap gap-1">
            {inc.cells?.map((c) => (
              <span
                key={c}
                className="rounded border border-slate-200 bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700"
              >
                {c}
              </span>
            ))}
          </div>
        </td>
        <td className="px-3 py-2.5 font-mono text-slate-700">{formatUtcTimestamp(inc.start)}</td>
        <td className="px-3 py-2.5 font-mono text-slate-700">{formatUtcTimestamp(inc.end)}</td>
        <td className="px-3 py-2.5 tabular-nums text-slate-800">
          {formatDurationMinutes(inc.start, inc.end)}
        </td>
        <td className="px-3 py-2.5">
          <span
            className={`inline-flex items-center rounded px-2 py-0.5 text-[11px] font-medium ${
              inc.planned
                ? "bg-emerald-50 text-emerald-800 ring-1 ring-inset ring-emerald-200"
                : "bg-red-50 text-red-800 ring-1 ring-inset ring-red-200"
            }`}
          >
            {inc.planned ? "Planned" : "Unplanned"}
          </span>
        </td>
        <td className="px-3 py-2.5 font-mono text-slate-700">{inc.ticket || "—"}</td>
      </tr>
      {isOpen && (
        <tr className="bg-slate-50">
          <td colSpan={8} className="px-6 py-3 text-xs text-slate-700">
            <div className="grid gap-2 sm:grid-cols-3">
              <div>
                <span className="font-semibold text-slate-900">Site:</span> {inc.site_id}
              </div>
              <div>
                <span className="font-semibold text-slate-900">Classification:</span>{" "}
                {inc.planned ? `Planned (${inc.ticket || "No ticket"})` : "Unplanned"}
              </div>
              <div>
                <span className="font-semibold text-slate-900">Duration:</span>{" "}
                {formatDurationMinutes(inc.start, inc.end)}
              </div>
              <div className="sm:col-span-3">
                <span className="font-semibold text-slate-900">Affected Cells ({inc.cells?.length ?? 0}):</span>{" "}
                <span className="font-mono">{inc.cells?.join(", ") || "—"}</span>
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}
