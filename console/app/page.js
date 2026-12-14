import SummaryCards from "@/components/dashboard/SummaryCards";
import IncidentTable from "@/components/dashboard/IncidentTable";
import NetworkHeatmap from "@/components/dashboard/NetworkHeatmap";
import SleepingCellCards from "@/components/dashboard/SleepingCellCards";
import TrafficChart from "@/components/charts/TrafficChart";

export default function HomePage() {
  return (
    <main className="min-h-screen bg-zinc-50 p-6 text-zinc-900">
      <div className="mx-auto max-w-6xl space-y-6">
        <header className="border-b border-zinc-200 pb-4">
          <h1 className="text-2xl font-semibold tracking-tight">
            Cell Network Monitoring &amp; Analytics
          </h1>
          <p className="mt-1 text-sm text-zinc-600">
            Static monitoring console for 480-cell network KPIs, incidents, and
            sleeping-cell candidates.
          </p>
        </header>

        <SummaryCards />
        <div className="grid gap-6 lg:grid-cols-2">
          <TrafficChart />
          <NetworkHeatmap />
        </div>
        <IncidentTable />
        <SleepingCellCards />
      </div>
    </main>
  );
}
