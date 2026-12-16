import { useEffect, useState } from "react";
import { LEVELS, formatTime } from "../format.js";

const METRICS = [
  ["risk", "Risk"],
  ["wind", "Wind"],
  ["rain", "Rain"],
  ["snow", "Snow"],
  ["", "Off"],
];

export default function ForecastControls({ heatmap, error, hour, setHour, metric, setMetric }) {
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => setHour((h) => (h + 1) % 49), 250);
    return () => clearInterval(timer);
  }, [playing, setHour]);

  if (error) return <div className="forecast">Heatmap unavailable: {error}</div>;
  if (!heatmap) return <div className="forecast">Loading 48-hour heatmap...</div>;

  const time = new Date(new Date(heatmap.start).getTime() + hour * 3600000);
  return (
    <div className="forecast">
      <div className="forecast-row">
        <button onClick={() => setPlaying(!playing)}>{playing ? "Pause" : "Play"}</button>
        <input
          type="range"
          min="0"
          max="48"
          value={hour}
          aria-label="Forecast hour after departure"
          onChange={(event) => setHour(Number(event.target.value))}
        />
        <strong>+{hour}h</strong>
        <span>{formatTime(time)}</span>
      </div>
      <div className="forecast-row">
        {METRICS.map(([value, label]) => (
          <button
            key={label}
            className={metric === value ? "active" : ""}
            onClick={() => setMetric(value)}
          >
            {label}
          </button>
        ))}
        <span className="legend">
          {LEVELS.map((level) => (
            <span key={level.name}>
              <i style={{ background: level.color }} />
              {level.name}
            </span>
          ))}
        </span>
      </div>
    </div>
  );
}
