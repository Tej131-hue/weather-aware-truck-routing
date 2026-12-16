"""Hourly risk on a grid covering the corridor around all routes, for 48 hours."""

from datetime import timedelta
from math import floor

from .geo import cumulative_miles, interpolate
from .risk import RAIN_IN_HR, SNOW_IN_HR, WIND_MPH, assess
from .weather import conditions_at, get_forecasts, grid_key

HOURS = 48
MAX_CELLS = 220
SPACINGS = (0.25, 0.4, 0.6, 0.8, 1.0, 1.4, 2.0, 3.0, 4.0)


def fill_gaps(cells, reach=2):
    """Add slivers left between neighbouring corridors, so the map has no holes."""
    rows = [r for r, _ in cells]
    cols = [c for _, c in cells]
    filled = set(cells)
    for row in range(min(rows), max(rows) + 1):
        for col in range(min(cols), max(cols) + 1):
            for dr, dc in ((1, 0), (0, 1)):
                sides = [
                    any((row + s * dr * k, col + s * dc * k) in cells for k in range(1, reach + 1))
                    for s in (-1, 1)
                ]
                if all(sides):
                    filled.add((row, col))
    return filled


def corridor_grid(paths):
    """Pick the finest grid spacing whose corridor stays within MAX_CELLS."""
    for spacing in SPACINGS:
        cells = set()
        for path in paths:
            miles = cumulative_miles(path)
            step = spacing * 30  # about half a cell
            for i in range(int(miles[-1] / step) + 2):
                lat = interpolate(miles, [p[0] for p in path], i * step)
                lon = interpolate(miles, [p[1] for p in path], i * step)
                row, col = floor(lat / spacing + 0.5), floor(lon / spacing + 0.5)
                cells.update((row + dr, col + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1))
        cells = fill_gaps(cells)
        if len(cells) <= MAX_CELLS:
            break
    points = [(round(r * spacing, 3), round(c * spacing, 3)) for r, c in sorted(cells)]
    return spacing, points


def build_heatmap(departure, load_lb, paths):
    spacing, points = corridor_grid(paths)
    start = departure.replace(minute=0, second=0, microsecond=0)
    forecasts = get_forecasts(points, start, start + timedelta(hours=HOURS))
    cells = []
    for lat, lon in points:
        hourly = forecasts[grid_key(lat, lon)]
        values = []
        for offset in range(HOURS + 1):
            weather = conditions_at(hourly, start + timedelta(hours=offset))
            if weather is None:
                values.append(None)
                continue
            wind, rain, snow = weather["wind_mph"], weather["rain_in_hr"], weather["snow_in_hr"]
            values.append([assess(wind, rain, snow, load_lb)[0], wind, rain, snow])
        cells.append({"lat": lat, "lon": lon, "hours": values})
    return {
        "start": start,
        "spacing": spacing,
        "thresholds": {"wind": WIND_MPH, "rain": RAIN_IN_HR, "snow": SNOW_IN_HR},
        "cells": cells,
    }

