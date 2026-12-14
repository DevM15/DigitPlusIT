"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { loadDashboardData } from "@/lib/loadDashboardData";
import DashboardHeader from "@/components/dashboard/DashboardHeader";
import SummaryCards from "@/components/dashboard/SummaryCards";
import CellHeatmap from "@/components/dashboard/CellHeatmap";
import IncidentTable from "@/components/dashboard/IncidentTable";
import SleepingSuspects from "@/components/dashboard/SleepingSuspects";

export default function ConsolePage() {
  const [data, setData] = useState({});
  const [errors, setErrors] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedCell, setSelectedCell] = useState(null);

  const fetchAll = useCallback(async () => {
    setLoading(true);
    const res = await loadDashboardData();
    setData(res.data);
    setErrors(res.errors);
    setLoading(false);
  }, []);

  useEffect(() => {
    let active = true;
    loadDashboardData().then((res) => {
      if (!active) return;
      setData(res.data);
      setErrors(res.errors);
      setLoading(false);
    });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <DashboardHeader
        summary={data.summary}
        onRefresh={fetchAll}
        loading={loading}
      />

      <main className="mx-auto max-w-[1440px] space-y-5 p-4 sm:p-6">
        {errors.length > 0 && (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <div className="font-semibold">Failed to load one or more data files:</div>
              <ul className="mt-1 list-disc pl-4">
                {errors.map((err) => (
                  <li key={err}>{err}</li>
                ))}
              </ul>
            </div>
          </div>
        )}

        <SummaryCards summary={data.summary} />

        <CellHeatmap
          heatmap={data.heatmap}
          datasetStart={data.summary?.dataset_start}
          selectedCell={selectedCell}
          onSelectCell={setSelectedCell}
        />

        <IncidentTable incidents={data.incidents} />

        <SleepingSuspects
          sleeping={data.sleeping}
          selectedCell={selectedCell}
          onSelectCell={setSelectedCell}
        />
      </main>
    </div>
  );
}
