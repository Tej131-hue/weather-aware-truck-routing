from datetime import datetime, timedelta, timezone
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from trips.services import routing
from trips.services.errors import ServiceError
from trips.services.geo import decode_polyline
from trips.services.planner import checkpoint_miles, summarize
from trips.services.weather import conditions_at

from .fakes import FakeServices, encode_polyline, line

KANSAS_CITY, ST_LOUIS = "39.10,-94.58", "38.63,-90.20"


def soon(hours=2):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


class PlanApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.fake = FakeServices()
        for target in ("routing", "weather", "geocoding"):
            patcher = mock.patch(f"trips.services.{target}.request_json", self.fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def post(self, url, **body):
        data = {"departure": soon(), "load_lb": 42_000, **body}
        return self.client.post(url, data, content_type="application/json")

    def plan(self, **body):
        body = {"origin": KANSAS_CITY, "destination": ST_LOUIS, **body}
        return self.post("/api/plan", **body)

    def test_returns_three_ranked_routes_avoiding_the_storm(self):
        response = self.plan(interval_miles=10)
        self.assertEqual(response.status_code, 200, response.content)
        routes = response.json()["routes"]
        self.assertEqual([r["rank"] for r in routes], [1, 2, 3])
        keys = [r["summary"]["miles_by_level"][::-1][:3] for r in routes]
        self.assertEqual(keys, sorted(keys))
        etas = [cp["eta"] for cp in routes[0]["checkpoints"]]
        self.assertEqual(etas, sorted(etas))
        self.assertIn("is recommended", response.json()["recommendation"])

    def test_nearby_points_share_one_weather_request(self):
        self.plan()
        self.assertEqual(self.fake.calls.count("Weather service"), 1)

    def test_heatmap_covers_48_hours(self):
        route = self.plan().json()["routes"][0]
        response = self.post("/api/heatmap", paths=[route["geometry"]])
        self.assertEqual(response.status_code, 200, response.content)
        cells = response.json()["cells"]
        self.assertTrue(0 < len(cells) <= 220)
        self.assertTrue(all(len(c["hours"]) == 49 and c["hours"][48] for c in cells))

    def test_rejects_bad_input(self):
        for body in (
            {"departure": soon(-48)},
            {"departure": soon(24 * 30)},
            {"load_lb": 90_000},
            {"interval_miles": 7},
        ):
            self.assertEqual(self.plan(**body).status_code, 400, body)

    def test_upstream_failure_is_reported(self):
        def down(*args, **kwargs):
            raise ServiceError("Router is unavailable.")

        with mock.patch("trips.services.routing.request_json", down):
            response = self.plan()
        self.assertEqual(response.status_code, 502)
        self.assertIn("unavailable", response.json()["detail"])


class RoutingTests(SimpleTestCase):
    def test_falls_back_to_osrm_with_detours(self):
        def fake(method, url, service, **kwargs):
            if service == "Truck router":
                raise ServiceError("too long")
            coords = url.rsplit("/", 1)[1].split(";")
            points = line([tuple(map(float, c.split(",")))[::-1] for c in coords])
            return {"routes": [{
                "geometry": encode_polyline(points),
                "duration": 14_000,
                "legs": [{"annotation": {"duration": [14_000 / (len(points) - 1)] * (len(points) - 1)}}],
            }]}

        start, end = {"lat": 39.1, "lon": -94.58}, {"lat": 38.63, "lon": -90.2}
        with mock.patch.object(routing, "request_json", fake):
            routes = routing.get_routes(start, end, 20_000)
        self.assertEqual(len(routes), 3)
        self.assertEqual({r.source for r in routes}, {"car"})

    def test_truck_speed_cap(self):
        route = routing.build_route([(0, 0), (0, 1)], [60], "car")
        self.assertAlmostEqual(route.distance_miles / route.duration_seconds * 3600, 62, places=3)


class MathTests(SimpleTestCase):
    def test_polyline_round_trip(self):
        points = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
        for decoded, original in zip(decode_polyline(encode_polyline(points)), points):
            self.assertAlmostEqual(decoded[0], original[0], places=5)
            self.assertAlmostEqual(decoded[1], original[1], places=5)

    def test_checkpoints_include_both_ends(self):
        self.assertEqual(checkpoint_miles(60, 25), [0, 25, 50, 60])
        self.assertEqual(checkpoint_miles(50.4, 25), [0, 25, 50.4])
        self.assertEqual(checkpoint_miles(0.5, 25), [0, 0.5])

    def test_miles_by_level_add_up_to_the_route(self):
        checkpoints = [
            {"mile": m, "level": lv, "wind_mph": 0, "rain_in_hr": 0, "snow_in_hr": 0}
            for m, lv in ((0, 0), (25, 3), (40, 0))
        ]
        self.assertEqual(summarize(checkpoints)["miles_by_level"], [20.0, 0, 0, 20.0, 0])

    def test_precipitation_uses_the_hour_that_ends_after_the_eta(self):
        base = datetime(2026, 1, 1, tzinfo=timezone.utc)
        hourly = {
            "time": [int(base.timestamp()) + 3600 * i for i in range(3)],
            "wind_speed_10m": [10, 20, 30], "wind_gusts_10m": [None] * 3,
            "rain": [0, 0.2, 0.9], "showers": [0, 0.1, 0], "snowfall": [0, 0, 0],
        }
        weather = conditions_at(hourly, base + timedelta(minutes=20))
        self.assertEqual((weather["wind_mph"], weather["rain_in_hr"]), (10, 0.3))
        self.assertIsNone(conditions_at(hourly, base + timedelta(hours=5)))
