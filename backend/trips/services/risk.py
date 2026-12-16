"""The assessment's weather and load rules, and the route ranking.

Boundary choices (the table leaves them open): a value on a shared edge takes
the higher level (0.25 in/hr rain is High); "No Travel" rain and snow must be
strictly above 1.00 and 3.0 in/hr, as written.
"""

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = range(5)
LABELS = ("Low", "Moderate", "High", "Severe", "No Travel")

WIND_MPH = (25, 35, 45, 55)
RAIN_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_HR = (0.5, 1.0, 2.0, 3.0)


def _level(value, bounds, top_is_exclusive=False):
    level = sum(value >= b for b in bounds[:3])
    top = value > bounds[3] if top_is_exclusive else value >= bounds[3]
    return NO_TRAVEL if top else level


def wind_level(mph, load_lb):
    level = _level(mph, WIND_MPH)
    if level == SEVERE and load_lb > 30_000:
        return NO_TRAVEL
    if level == HIGH and load_lb > 40_000:
        return SEVERE
    return level


def assess(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """Return (overall level, [names of the conditions that set it])."""
    levels = {
        "wind": wind_level(wind_mph, load_lb),
        "rain": _level(rain_in_hr, RAIN_IN_HR, top_is_exclusive=True),
        "snow": _level(snow_in_hr, SNOW_IN_HR, top_is_exclusive=True),
    }
    worst = max(levels.values())
    return worst, [name for name, level in levels.items() if level == worst and worst > LOW]


def rank_key(summary):
    """Lower is better. No Travel is ranked ahead of the four listed criteria."""
    return (
        round(summary["miles_by_level"][NO_TRAVEL], 1),
        round(summary["miles_by_level"][SEVERE], 1),
        round(summary["miles_by_level"][HIGH], 1),
        round(summary["average_risk"], 2),
        summary["duration_hours"],
    )
