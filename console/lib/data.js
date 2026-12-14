/**
 * Load generated JSON data from public/data/ for the static monitoring console.
 */
export async function fetchDashboardData(filename) {
  const res = await fetch(`/data/${filename}`);
  if (!res.ok) {
    throw new Error(`Failed to load /data/${filename}: ${res.status}`);
  }
  return res.json();
}
