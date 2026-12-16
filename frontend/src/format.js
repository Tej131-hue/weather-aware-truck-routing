export const LEVELS = [
  { name: "Low", color: "#2e9d57" },
  { name: "Moderate", color: "#e5b400" },
  { name: "High", color: "#f07a1a" },
  { name: "Severe", color: "#d7322d" },
  { name: "No Travel", color: "#6b1f7c" },
];

export const ROUTE_COLORS = { A: "#1769e0", B: "#0f8b8d", C: "#8a5a2b" };

export const formatTime = (value) =>
  new Date(value).toLocaleString([], {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });

export function formatDuration(hours) {
  const minutes = Math.round(hours * 60);
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, "0")}m`;
}

/** Value for <input type="datetime-local">, in the browser's time zone. */
export function toLocalInput(date) {
  const shifted = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
  return shifted.toISOString().slice(0, 16);
}
