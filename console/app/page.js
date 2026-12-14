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
  const [activeTab, setActiveTab] = useState("heatmap");
  const [globalSearch, setGlobalSearch] = useState("");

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

  const handleSelectCellAndShowMap = useCallback((cellId) => {
    setSelectedCell(cellId);
    if (cellId) setActiveTab("heatmap");
  }, []);

  const tabs = [
    { id: "heatmap", label: "All cells over time" },
    { id: "incidents", label: `Incidents (${data.incidents?.length ?? 0})` },
    { id: "sleeping", label: `Sleeping-cell suspects (${data.summary?.sleeping_suspects ?? 0})` },
  ];

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#f7f6f2] text-[#1f2430]">
      <DashboardHeader
        summary={data.summary}
        incidents={data.incidents}
        sleeping={data.sleeping}
        globalSearch={globalSearch}
        onGlobalSearchChange={setGlobalSearch}
        onRefresh={fetchAll}
        loading={loading}
      />

      <main className="mx-auto flex w-full max-w-[1320px] flex-1 min-h-0 flex-col gap-3 p-3 sm:px-6 sm:py-4">
        {errors.length > 0 && (
          <div
            role="alert"
            className="flex shrink-0 items-start gap-2.5 rounded-lg border border-[#d92d20]/30 bg-red-50 px-4 py-2 text-xs text-[#d92d20]"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <span className="font-semibold">Data load error:</span> {errors.join("; ")}
            </div>
          </div>
        )}

        <div className="shrink-0">
          <SummaryCards summary={data.summary} />
        </div>

        <div
          role="tablist"
          aria-label="Console views"
          className="flex shrink-0 items-center gap-1 self-start rounded-full border border-[#e6e3dc] bg-white p-1"
        >
          {tabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setActiveTab(tab.id)}
                className={`rounded-full px-3.5 py-1 text-xs font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-[#2f4b7c] ${
                  isActive
                    ? "bg-[#2f4b7c] text-white"
                    : "text-[#6b7180] hover:bg-[#f7f6f2] hover:text-[#1f2430]"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="flex-1 min-h-0 overflow-hidden" role="tabpanel">
          {activeTab === "heatmap" && (
            <CellHeatmap
              heatmap={data.heatmap}
              datasetStart={data.summary?.dataset_start}
              selectedCell={selectedCell}
              onSelectCell={setSelectedCell}
              globalSearch={globalSearch}
            />
          )}
          {activeTab === "incidents" && (
            <IncidentTable
              incidents={data.incidents}
              onSelectCell={handleSelectCellAndShowMap}
              globalSearch={globalSearch}
            />
          )}
          {activeTab === "sleeping" && (
            <SleepingSuspects
              sleeping={data.sleeping}
              selectedCell={selectedCell}
              onSelectCell={handleSelectCellAndShowMap}
              globalSearch={globalSearch}
            />
          )}
        </div>
      </main>
    </div>
  );
}
