"""Open-Meteo hourly forecasts for many points at once."""

from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.cache import cache

from .errors import ServiceError
from .http import request_json

BATCH = 100
VARIABLES = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
HOUR = 3600


def grid_key(lat, lon):
    """Points within about 0.1 degree share one forecast."""
    return (round(lat, 1), round(lon, 1))


def _fetch(cells, start_date, end_date):
    data = request_json(
        "GET",
        settings.OPEN_METEO_URL,
        "Weather service",
        params={
            "latitude": ",".join(str(c[0]) for c in cells),
            "longitude": ",".join(str(c[1]) for c in cells),
            "hourly": VARIABLES,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "start_date": start_date,
            "end_date": end_date,
        },
    )
    results = data if isinstance(data, list) else [data]
    if len(results) != len(cells):
        raise ServiceError("Weather service returned an incomplete response.")
    return [r["hourly"] for r in results]


def get_forecasts(points, start, end):
    """Map each point's grid cell to its hourly series covering start..end (UTC)."""
    start_date = start.astimezone(timezone.utc).date().isoformat()
    last = datetime.now(timezone.utc) + timedelta(days=15)
    end_date = min(end + timedelta(hours=2), last).astimezone(timezone.utc).date().isoformat()

    forecasts, missing = {}, []
    for cell in dict.fromkeys(grid_key(*p) for p in points):
        key = f"wx:{cell[0]}:{cell[1]}:{start_date}:{end_date}"
        if (hit := cache.get(key)) is not None:
            forecasts[cell] = hit
        else:
            missing.append((cell, key))

    for i in range(0, len(missing), BATCH):
        chunk = missing[i : i + BATCH]
        for (cell, key), hourly in zip(chunk, _fetch([c for c, _ in chunk], start_date, end_date)):
            forecasts[cell] = hourly
            cache.set(key, hourly, 1800)
    return forecasts


def conditions_at(hourly, when):
    """Weather at a moment, or None when the forecast does not reach it.

    Wind is instantaneous, so take the nearest hour. Rain and snow are totals
    for the *preceding* hour, so take the hour that ends after `when`.
    """
    times, ts = hourly["time"], when.timestamp()
    if not times or ts < times[0] or ts > times[-1]:
        return None
    nearest = min(len(times) - 1, int((ts - times[0] + HOUR / 2) // HOUR))
    ending = min(len(times) - 1, int(-(-(ts - times[0]) // HOUR)))

    wind = hourly["wind_speed_10m"][nearest]
    gust = hourly["wind_gusts_10m"][nearest]
    rain = hourly["rain"][ending]
    showers = hourly["showers"][ending]
    snow = hourly["snowfall"][ending]
    if None in (wind, rain, snow):
        return None
    return {
        "wind_mph": round(wind, 1),
        "gust_mph": None if gust is None else round(gust, 1),
        "rain_in_hr": round(rain + (showers or 0), 3),
        "snow_in_hr": round(snow, 3),
    }
