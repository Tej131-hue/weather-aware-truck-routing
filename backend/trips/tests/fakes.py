"""Stand-ins for the external services, shaped like their real responses."""

from datetime import datetime, timedelta, timezone

from trips.services.geo import haversine_mi


def encode_polyline(points, precision=6):
    out, previous = [], (0, 0)
    for point in points:
        scaled = tuple(round(v * 10**precision) for v in point)
        for value, last in zip(scaled, previous):
            delta = value - last
            delta = ~(delta << 1) if delta < 0 else delta << 1
            while delta >= 0x20:
                out.append(chr((0x20 | (delta & 0x1F)) + 63))
                delta >>= 5
            out.append(chr(delta + 63))
        previous = scaled
    return "".join(out)


def line(waypoints, bend=0.0, n=60):
    """Straight segments between waypoints, optionally bowed sideways."""
    points = []
    for a, b in zip(waypoints, waypoints[1:]):
        for i in range(n):
            t = i / n
            offset = bend * 4 * t * (1 - t)
            points.append((a[0] + (b[0] - a[0]) * t + offset, a[1] + (b[1] - a[1]) * t))
    return points + [waypoints[-1]]


def valhalla_trip(points):
    miles = sum(haversine_mi(a, b) for a, b in zip(points, points[1:]))
    step = {"begin_shape_index": 0, "end_shape_index": len(points) - 1,
            "time": miles / 55 * 3600}
    return {"legs": [{"shape": encode_polyline(points), "maneuvers": [step]}]}


class FakeServices:
    """Replaces `request_json`. Weather is a windy, rainy blob over mid-Missouri."""

    def __init__(self):
        self.calls = []

    def __call__(self, method, url, service, **kwargs):
        self.calls.append(service)
        if service == "Truck router":
            ends = [(p["lat"], p["lon"]) for p in kwargs["json"]["locations"]]
            trips = [valhalla_trip(line(ends, bend)) for bend in (0.0, 1.2, -1.2)]
            return {"trip": trips[0], "alternates": [{"trip": t} for t in trips[1:]]}
        if service == "Weather service":
            return self.weather(kwargs["params"])
        raise AssertionError(f"Unexpected call to {service}")

    def weather(self, params):
        start = datetime.fromisoformat(params["start_date"]).replace(tzinfo=timezone.utc)
        end = datetime.fromisoformat(params["end_date"]).replace(tzinfo=timezone.utc)
        count = int((end - start + timedelta(days=1)).total_seconds() // 3600)
        times = [int(start.timestamp()) + 3600 * i for i in range(count)]
        results = []
        for lat, lon in zip(params["latitude"].split(","), params["longitude"].split(",")):
            near = max(0.0, 1 - haversine_mi((float(lat), float(lon)), (38.8, -92.2)) / 160)
            results.append({"hourly": {
                "time": times,
                "wind_speed_10m": [8 + 42 * near] * count,
                "wind_gusts_10m": [12 + 50 * near] * count,
                "rain": [0.4 * near] * count,
                "showers": [0.0] * count,
                "snowfall": [0.0] * count,
            }})
        return results if len(results) > 1 else results[0]
