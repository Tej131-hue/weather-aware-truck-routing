import { useCallback, useRef, useState } from "react";
import { fetchHeatmap, planTrip } from "./api.js";
import ForecastControls from "./components/ForecastControls.jsx";
import MapView from "./components/MapView.jsx";
import RouteList from "./components/RouteList.jsx";
import TripForm from "./components/TripForm.jsx";

/** Keep the heatmap request small: at most 600 vertices per route. */
function thin(points, max = 600) {
  const step = Math.max(1, Math.ceil(points.length / (max - 1)));
  return [...points.filter((_, i) => i % step === 0), points.at(-1)];
}

export default function App() {
  const [plan, setPlan] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [heatmap, setHeatmap] = useState(null);
  const [heatmapError, setHeatmapError] = useState("");
  const [hour, setHour] = useState(0);
  const [metric, setMetric] = useState("risk");
  const request = useRef(null);
  const select = useCallback((id) => setSelectedId(id), []);

  async function submit(trip) {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError("");
    setHeatmapError("");
    try {
      const result = await planTrip(trip, controller.signal);
      setPlan(result);
      setSelectedId(result.routes[0].id);
      setHeatmap(null);
      setHour(0);
      setLoading(false);
      const body = {
        departure: trip.departure,
        load_lb: trip.load_lb,
        paths: result.routes.map((r) => thin(r.geometry)),
      };
      fetchHeatmap(body, controller.signal)
        .then(setHeatmap)
        .catch((e) => e.name !== "AbortError" && setHeatmapError(e.message));
    } catch (e) {
      if (e.name === "AbortError") return;
      setError(e.message);
      setLoading(false);
    }
  }

  return (
    <div className="app">
      <aside>
        <h1>Weather-Aware Truck Routing</h1>
        <TripForm loading={loading} onSubmit={submit} />
        {error && (
          <p className="alert danger" role="alert">
            {error}
          </p>
        )}
        {plan && (
          <>
            {plan.warning && (
              <p className="alert danger" role="alert">
                {plan.warning}
              </p>
            )}
            <p className="alert">{plan.recommendation}</p>
            {plan.notices.map((notice) => (
              <p key={notice} className="note">
                {notice}
              </p>
            ))}
            <RouteList routes={plan.routes} selectedId={selectedId} onSelect={select} />
          </>
        )}
      </aside>
      <main>
        <MapView
          plan={plan}
          selectedId={selectedId}
          onSelect={select}
          heatmap={heatmap}
          hour={hour}
          metric={metric}
        />
        {plan && (
          <ForecastControls
            heatmap={heatmap}
            error={heatmapError}
            hour={hour}
            setHour={setHour}
            metric={metric}
            setMetric={setMetric}
          />
        )}
      </main>
    </div>
  );
}
