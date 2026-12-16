import { LEVELS } from "./format.js";

/*
 * Draws the corridor forecast onto a small canvas that Leaflet stretches over
 * the map. Pixel weights depend only on the grid, so they are computed once;
 * moving the time slider only re-blends values, which keeps it smooth.
 */

const WIDTH = 360;
const RGB = LEVELS.map(({ color }) =>
  [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)),
);

const mercatorY = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
const inverseMercatorY = (y) => ((Math.atan(Math.exp(y)) - Math.PI / 4) * 360) / Math.PI;

export function createHeatmapRenderer({ cells, spacing, thresholds }) {
  const lats = cells.map((c) => c.lat);
  const lons = cells.map((c) => c.lon);
  const south = Math.min(...lats) - spacing;
  const north = Math.max(...lats) + spacing;
  const west = Math.min(...lons) - spacing;
  const east = Math.max(...lons) + spacing;

  const top = mercatorY(north);
  const span = top - mercatorY(south);
  const aspect = span / (((east - west) * Math.PI) / 180);
  const width = aspect > 1.5 ? Math.round((WIDTH * 1.5) / aspect) : WIDTH;
  const height = Math.max(1, Math.round(width * aspect));

  // For each pixel: nearby cells and their Gaussian weights.
  const reach = spacing * 1.5;
  const sigma2 = 2 * (spacing * 0.55) ** 2;
  const pixels = [];
  const lonAt = (x) => west + ((x + 0.5) / width) * (east - west);
  const latAt = (y) => inverseMercatorY(top - ((y + 0.5) / height) * span);
  for (let y = 0; y < height; y++) {
    const lat = latAt(y);
    const row = cells
      .map((c, index) => ({ index, dLat: c.lat - lat, lon: c.lon }))
      .filter((c) => Math.abs(c.dLat) < reach);
    for (let x = 0; x < width; x++) {
      const lon = lonAt(x);
      const near = [];
      let total = 0;
      for (const c of row) {
        const d2 = c.dLat ** 2 + (c.lon - lon) ** 2;
        if (d2 > reach ** 2) continue;
        const weight = Math.exp(-d2 / sigma2);
        near.push([c.index, weight]);
        total += weight;
      }
      if (total > 0.02) pixels.push({ offset: (y * width + x) * 4, near, total });
    }
  }

  /** Continuous 0..4 score so colours blend between the level bands. */
  function score(hour, metric) {
    if (!hour) return null;
    const [level, wind, rain, snow] = hour;
    if (metric === "risk") return level;
    const value = { wind, rain, snow }[metric];
    const bounds = [0, ...thresholds[metric]];
    for (let i = 1; i < bounds.length; i++) {
      if (value < bounds[i]) return i - 1 + (value - bounds[i - 1]) / (bounds[i] - bounds[i - 1]);
    }
    return 4;
  }

  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  const image = context.createImageData(width, height);

  return {
    bounds: [
      [south, west],
      [north, east],
    ],
    render(offset, metric) {
      const values = cells.map((c) => score(c.hours[offset], metric));
      image.data.fill(0);
      for (const { offset: at, near, total } of pixels) {
        let sum = 0;
        let weights = 0;
        for (const [index, weight] of near) {
          if (values[index] === null) continue;
          sum += values[index] * weight;
          weights += weight;
        }
        if (!weights) continue;
        const value = Math.min(4, sum / weights);
        const low = Math.floor(value);
        const high = Math.min(4, low + 1);
        for (let k = 0; k < 3; k++) {
          image.data[at + k] = RGB[low][k] + (RGB[high][k] - RGB[low][k]) * (value - low);
        }
        // Fade the corridor edge; keep calm weather faint.
        image.data[at + 3] = Math.min(1, total * 1.5) * (75 + Math.min(value, 2) * 50);
      }
      context.putImageData(image, 0, 0);
      return canvas.toDataURL();
    },
  };
}
