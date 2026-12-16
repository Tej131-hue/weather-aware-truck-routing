"""Route options.

Order of preference:
1. Valhalla truck profile with alternates (respects truck restrictions).
2. Valhalla via a detour point, when it returns fewer than three.
3. OSRM (car profile) as a fallback, e.g. when a trip exceeds the public
   Valhalla server's distance limit. Such routes are flagged in the UI.
"""

import logging
import time
from dataclasses import dataclass

from django.conf import settings

from .errors import ServiceError
from .geo import cumulative_miles, decode_polyline, haversine_mi, interpolate, point_at
from .http import request_json

logger = logging.getLogger(__name__)

ROUTE_COUNT = 3
TRUCK_MAX_MPH = 62.0
TARE_LB = 35_000  # empty tractor + trailer, used for road weight limits
LB_PER_TONNE = 2204.62
METERS_PER_MILE = 1609.344
DETOUR_FRACTIONS = (0.12, -0.12, 0.25, -0.25)
MAX_DETOUR_RATIO = 1.6


@dataclass
class Route:
    points: list  # [(lat, lon)]
    miles: list  # cumulative miles at each point
    seconds: list  # cumulative driving seconds at each point
    source: str  # "truck" or "car"

    @property
    def distance_miles(self):
        return self.miles[-1]

    @property
    def duration_seconds(self):
        return self.seconds[-1]


def build_route(points, segment_seconds, source):
    """Create a Route, never letting a segment exceed truck cruising speed."""
    miles = cumulative_miles(points)
    seconds = [0.0]
    for i, raw in enumerate(segment_seconds):
        floor = (miles[i + 1] - miles[i]) / TRUCK_MAX_MPH * 3600
        seconds.append(seconds[-1] + max(raw, floor))
    return Route(points, miles, seconds, source)


def _valhalla_segments(leg, points):
    """Spread each maneuver's time over its shape segments by length."""
    miles = cumulative_miles(points)
    segments = [0.0] * (len(points) - 1)
    for step in leg["maneuvers"]:
        start, end = step["begin_shape_index"], step["end_shape_index"]
        span = miles[end] - miles[start]
        for i in range(start, end):
            share = (miles[i + 1] - miles[i]) / span if span else 1 / (end - start)
            segments[i] = step["time"] * share
    return segments


def _valhalla(places, load_lb, alternates=0):
    locations = [{"lat": p["lat"], "lon": p["lon"], "type": "break"} for p in places]
    for middle in locations[1:-1]:
        middle["type"] = "through"
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": {"weight": round((load_lb + TARE_LB) / LB_PER_TONNE, 1)}},
        "alternates": alternates,
        "units": "miles",
    }
    data = request_json(
        "POST", f"{settings.VALHALLA_URL}/route", "Truck router", retries=1, json=body
    )
    routes = []
    for trip in [data["trip"]] + [a["trip"] for a in data.get("alternates", [])]:
        points, segments = [], []
        for leg in trip["legs"]:
            shape = decode_polyline(leg["shape"])
            segments += _valhalla_segments(leg, shape)
            if points:
                segments.insert(len(points) - 1, 0.0)
            points += shape
        routes.append(build_route(points, segments, "truck"))
    return routes


def _osrm(places, load_lb, alternates=0):
    coords = ";".join(f"{p['lon']},{p['lat']}" for p in places)
    data = request_json(
        "GET",
        f"{settings.OSRM_URL}/route/v1/driving/{coords}",
        "Router",
        params={
            "alternatives": str(alternates) if alternates else "false",
            "overview": "full",
            "geometries": "polyline6",
            "annotations": "duration",
        },
    )
    routes = []
    for item in data.get("routes", []):
        points = decode_polyline(item["geometry"])
        segments = [d for leg in item["legs"] for d in leg["annotation"]["duration"]]
        if len(segments) != len(points) - 1:  # fall back to a uniform speed
            miles = cumulative_miles(points)
            segments = [
                item["duration"] * (b - a) / miles[-1] for a, b in zip(miles, miles[1:])
            ]
        routes.append(build_route(points, segments, "car"))
    return routes


def is_distinct(candidate, others, min_share=0.15):
    """True if enough of the candidate runs away from every existing route."""
    # "Away" means 5 miles on long trips, less on short ones.
    tolerance_mi = min(5.0, max(0.3, candidate.distance_miles * 0.03))
    samples = [
        point_at(candidate.points, candidate.miles, candidate.distance_miles * i / 40)
        for i in range(41)
    ]
    for other in others:
        step = max(tolerance_mi / 2, other.distance_miles / 1000)
        count = int(other.distance_miles / step) + 1
        lat = [p[0] for p in other.points]
        lon = [p[1] for p in other.points]
        dense = [
            (interpolate(other.miles, lat, i * step), interpolate(other.miles, lon, i * step))
            for i in range(count + 1)
        ]
        away = sum(
            all(haversine_mi(s, d) > tolerance_mi + step / 2 for d in dense) for s in samples
        )
        if away / len(samples) < min_share:
            return False
    return True


def detour_point(start, end, fraction):
    """A point beside the middle of the trip, offset by a fraction of its length."""
    mid_lat = (start["lat"] + end["lat"]) / 2
    mid_lon = (start["lon"] + end["lon"]) / 2
    return {
        "lat": mid_lat + (end["lon"] - start["lon"]) * fraction,
        "lon": mid_lon - (end["lat"] - start["lat"]) * fraction,
    }


def _add(routes, candidates):
    for route in candidates:
        if len(routes) >= ROUTE_COUNT:
            return
        if not routes:
            routes.append(route)
            continue
        fastest = min(r.duration_seconds for r in routes)
        if route.duration_seconds <= fastest * MAX_DETOUR_RATIO and is_distinct(route, routes):
            routes.append(route)


def get_routes(start, end, load_lb):
    """Return up to three distinct routes from start to end."""
    routes, errors = [], []
    for provider in (_valhalla, _osrm):
        try:
            _add(routes, provider([start, end], load_lb, alternates=ROUTE_COUNT - 1))
        except ServiceError as exc:
            errors.append(exc)
            logger.warning("%s failed: %s", provider.__name__, exc)
            continue
        for fraction in DETOUR_FRACTIONS:
            if len(routes) >= ROUTE_COUNT:
                return routes
            if provider is _valhalla:
                time.sleep(1.1)  # public server allows 1 request per second
            try:
                _add(routes, provider([start, detour_point(start, end, fraction), end], load_lb))
            except ServiceError as exc:  # detour point may be offshore
                logger.info("Detour %s skipped: %s", fraction, exc)
        if len(routes) >= ROUTE_COUNT:
            break
    if not routes:
        message = str(errors[-1]) if errors else "No drivable route found between those places."
        raise ServiceError(message)
    return routes
