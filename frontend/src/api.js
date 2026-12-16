async function post(path, body, signal) {
  const response = await fetch(`/api/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw new Error(errorMessage(data, response.status));
  return data;
}

function errorMessage(data, status) {
  if (data?.detail) return data.detail;
  if (data) {
    return Object.entries(data)
      .map(([field, messages]) => `${field}: ${[messages].flat().join(" ")}`)
      .join("; ");
  }
  return `Server error (${status}). Please try again.`;
}

export const planTrip = (trip, signal) => post("plan", trip, signal);
export const fetchHeatmap = (body, signal) => post("heatmap", body, signal);
