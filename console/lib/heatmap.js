export const HEATMAP_STATES = {
  0: { label: "Up", color: "#dbe7df" },
  1: { label: "Down", color: "#d92d20" },
  2: { label: "No row", color: "#9a9a9a" },
  3: { label: "Decommissioned", color: "#3f3f3f" },
  4: { label: "Sleeping suspect", color: "#7b2cbf" },
};

export function slotToUtcLabel(slotIndex, datasetStartIso) {
  const base = datasetStartIso ? new Date(datasetStartIso) : new Date("2026-12-07T00:00:00Z");
  const baseMidnight = new Date(Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), base.getUTCDate(), 0, 0, 0));
  const dt = new Date(baseMidnight.getTime() + slotIndex * 5 * 60 * 1000);
  return (
    dt.toLocaleString("en-GB", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "short",
      hour: "2-digit",
      minute: "2-digit",
    }) + " IST"
  );
}
