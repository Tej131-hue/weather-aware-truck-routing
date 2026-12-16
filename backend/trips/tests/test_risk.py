from django.test import SimpleTestCase

from trips.services.risk import HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE, assess, rank_key


def level(wind=0, rain=0, snow=0, load=20_000):
    return assess(wind, rain, snow, load)[0]


class ThresholdTests(SimpleTestCase):
    def test_wind_table(self):
        cases = [(24.9, LOW), (25, MODERATE), (35, HIGH), (45, SEVERE), (55, NO_TRAVEL)]
        for mph, expected in cases:
            self.assertEqual(level(wind=mph), expected, mph)

    def test_rain_table(self):
        cases = [(0.09, LOW), (0.10, MODERATE), (0.25, HIGH), (0.50, SEVERE),
                 (1.00, SEVERE), (1.01, NO_TRAVEL)]
        for rate, expected in cases:
            self.assertEqual(level(rain=rate), expected, rate)

    def test_snow_table(self):
        cases = [(0.49, LOW), (0.5, MODERATE), (1.0, HIGH), (2.0, SEVERE),
                 (3.0, SEVERE), (3.1, NO_TRAVEL)]
        for rate, expected in cases:
            self.assertEqual(level(snow=rate), expected, rate)

    def test_load_rules_apply_strictly_above_the_limit(self):
        self.assertEqual(level(wind=45, load=30_000), SEVERE)
        self.assertEqual(level(wind=45, load=30_001), NO_TRAVEL)
        self.assertEqual(level(wind=35, load=40_000), HIGH)
        self.assertEqual(level(wind=35, load=40_001), SEVERE)
        self.assertEqual(level(wind=55, load=0), NO_TRAVEL)

    def test_worst_condition_wins_and_is_named(self):
        self.assertEqual(assess(26, 0.6, 0, 1000), (SEVERE, ["rain"]))


class RankingTests(SimpleTestCase):
    def summary(self, no_travel=0, severe=0, high=0, average=0, hours=10):
        return {"miles_by_level": [0, 0, high, severe, no_travel],
                "average_risk": average, "duration_hours": hours}

    def test_criteria_apply_in_order(self):
        ordered = [
            self.summary(average=0.1, hours=20),
            self.summary(average=0.5, hours=8),
            self.summary(average=0.5, hours=9),
            self.summary(high=10),
            self.summary(severe=1),
            self.summary(no_travel=1),
        ]
        self.assertEqual(sorted(reversed(ordered), key=rank_key), ordered)
