import L from "leaflet";
import { useEffect, useMemo, useRef } from "react";
import { LEVELS, ROUTE_COLORS, formatTime } from "../format.js";
import { createHeatmapRenderer } from "../heatmapRenderer.js";

function popup(route, cp) {
  return `<strong>${route.summary.name}, mile ${Math.round(cp.mile)}</strong><br>
    ETA ${formatTime(cp.eta)}<br>
    <b style="color:${LEVELS[cp.level].color}">${cp.risk}</b>
    ${cp.causes.length ? `(${cp.causes.join(", ")})` : ""}<br>
    Wind ${cp.wind_mph} mph (gusts ${cp.gust_mph ?? "n/a"})<br>
    Rain ${cp.rain_in_hr} in/hr, snow ${cp.snow_in_hr} in/hr`;
}

export default function MapView({ plan, selectedId, onSelect, heatmap, hour, metric }) {
  const element = useRef(null);
  const map = useRef(null);
  const routeLayer = useRef(null);
  const overlay = useRef(null);
  const renderer = useMemo(() => heatmap && createHeatmapRenderer(heatmap), [heatmap]);

  useEffect(() => {
    const instance = L.map(element.current, { preferCanvas: true }).setView([39.5, -96], 4);
    L.tileLayer("https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png", {
      attribution: "&copy; OpenStreetMap contributors &copy; CARTO | Weather: Open-Meteo",
      subdomains: "abcd",
      maxZoom: 19,
    }).addTo(instance);
    routeLayer.current = L.layerGroup().addTo(instance);
    map.current = instance;
    return () => {
      instance.remove();
      map.current = null;
    };
  }, []);

  // Fit the view only when a new plan arrives, not on every route click.
  useEffect(() => {
    if (!plan) return;
    const bounds = L.latLngBounds(plan.routes.flatMap((r) => r.geometry));
    map.current.fitBounds(bounds, { padding: [40, 40] });
  }, [plan]);

  useEffect(() => {
    const layer = routeLayer.current;
    layer.clearLayers();
    if (!plan) return;

    // Draw the selected route last so it sits on top.
    const ordered = [...plan.routes].sort((r) => (r.id === selectedId ? 1 : -1));
    for (const route of ordered) {
      const selected = route.id === selectedId;
      L.polyline(route.geometry, {
        color: ROUTE_COLORS[route.id],
        weight: selected ? 6 : 4,
        opacity: selected ? 0.95 : 0.55,
      })
        .bindTooltip(`${route.summary.name}${route.rank === 1 ? " (recommended)" : ""}`, {
          sticky: true,
        })
        .on("click", () => onSelect(route.id))
        .addTo(layer);

      for (const cp of route.checkpoints) {
        L.circleMarker([cp.lat, cp.lon], {
          radius: selected ? 6 : 3.5,
          color: selected ? "#fff" : ROUTE_COLORS[route.id],
          weight: selected ? 1.5 : 1,
          fillColor: LEVELS[cp.level].color,
          fillOpacity: 1,
        })
          .bindPopup(popup(route, cp))
          .addTo(layer);
      }
    }
    for (const [place, label] of [
      [plan.origin, "Origin"],
      [plan.destination, "Destination"],
    ]) {
      const text = document.createElement("span");
      text.textContent = `${label}: ${place.label}`;
      L.circleMarker([place.lat, place.lon], { radius: 9, color: "#111", fillColor: "#fff", fillOpacity: 1 })
        .bindTooltip(text)
        .addTo(layer);
    }
  }, [plan, selectedId, onSelect]);

  useEffect(() => {
    overlay.current?.remove();
    overlay.current = null;
  }, [renderer]);

  useEffect(() => {
    if (!renderer || !metric) {
      overlay.current?.remove();
      overlay.current = null;
      return;
    }
    const frame = requestAnimationFrame(() => {
      const url = renderer.render(hour, metric);
      if (overlay.current) overlay.current.setUrl(url);
      else overlay.current = L.imageOverlay(url, renderer.bounds, { opacity: 0.8 }).addTo(map.current);
    });
    return () => cancelAnimationFrame(frame);
  }, [renderer, hour, metric]);

  return <div ref={element} className="map" />;
}
