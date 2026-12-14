export const HEATMAP_STATES = {
  0: { label: "OK", color: "#10b981" },
  1: { label: "Down", color: "#ef4444" },
  2: { label: "Missing", color: "#cbd5e1" },
  3: { label: "Decommissioned", color: "#475569" },
  4: { label: "Sleeping", color: "#f59e0b" },
};

export function slotToUtcLabel(slotIndex, datasetStartIso) {
  const base = datasetStartIso ? new Date(datasetStartIso) : new Date("2026-12-07T00:00:00Z");
  const baseMidnight = new Date(Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), base.getUTCDate(), 0, 0, 0));
  const dt = new Date(baseMidnight.getTime() + slotIndex * 5 * 60 * 1000);
  return dt.toISOString().replace("T", " ").slice(0, 16) + " UTC";
}
