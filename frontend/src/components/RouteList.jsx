import { LEVELS, ROUTE_COLORS, formatDuration, formatTime } from "../format.js";

function RiskBar({ miles }) {
  const total = miles.reduce((a, b) => a + b, 0) || 1;
  return (
    <div className="risk-bar">
      {miles.map((value, level) =>
        value ? (
          <span
            key={LEVELS[level].name}
            title={`${LEVELS[level].name}: ${value.toFixed(0)} mi`}
            style={{ width: `${(value / total) * 100}%`, background: LEVELS[level].color }}
          />
        ) : null,
      )}
    </div>
  );
}

function Checkpoints({ checkpoints }) {
  return (
    <table className="checkpoints">
      <thead>
        <tr>
          <th>Mile</th>
          <th>ETA</th>
          <th>Wind</th>
          <th>Rain</th>
          <th>Snow</th>
          <th>Risk</th>
        </tr>
      </thead>
      <tbody>
        {checkpoints.map((cp) => (
          <tr key={cp.mile}>
            <td>{Math.round(cp.mile)}</td>
            <td>{formatTime(cp.eta)}</td>
            <td>{Math.round(cp.wind_mph)}</td>
            <td>{cp.rain_in_hr.toFixed(2)}</td>
            <td>{cp.snow_in_hr.toFixed(1)}</td>
            <td style={{ color: LEVELS[cp.level].color }}>{cp.risk}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function RouteList({ routes, selectedId, onSelect }) {
  return routes.map((route) => {
    const { summary } = route;
    const selected = route.id === selectedId;
    return (
      <section key={route.id} className={`route ${selected ? "selected" : ""}`}>
        <button className="route-head" aria-expanded={selected} onClick={() => onSelect(route.id)}>
          <span className="swatch" style={{ background: ROUTE_COLORS[route.id] }} />
          <strong>{summary.name}</strong>
          {route.rank === 1 && <em>Recommended</em>}
          <span className="level" style={{ background: LEVELS[summary.max_level].color }}>
            Max: {LEVELS[summary.max_level].name}
          </span>
          <span className="stats">
            {Math.round(summary.distance_miles)} mi · {formatDuration(summary.duration_hours)} ·
            arrives {formatTime(summary.arrival)}
          </span>
          <span className="stats">
            Severe {summary.miles_by_level[3].toFixed(0)} mi · High{" "}
            {summary.miles_by_level[2].toFixed(0)} mi · No Travel{" "}
            {summary.miles_by_level[4].toFixed(0)} mi · Avg risk {summary.average_risk.toFixed(2)}
          </span>
          <RiskBar miles={summary.miles_by_level} />
        </button>
        {selected && <Checkpoints checkpoints={route.checkpoints} />}
      </section>
    );
  });
}
