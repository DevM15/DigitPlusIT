/**
 * Shared formatting and utility helpers for the monitoring console.
 */
export function cn(...classes) {
  return classes.filter(Boolean).join(" ");
}
