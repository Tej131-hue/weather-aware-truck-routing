"""Turn a trip request into ranked, weather-scored routes."""

from datetime import timedelta

from .errors import ServiceError
from .geo import interpolate, point_at, thin
from .geocoding import geocode
from .risk import HIGH, LABELS, NO_TRAVEL, SEVERE, assess, rank_key
from .routing import ROUTE_COUNT, get_routes
from .weather import conditions_at, get_forecasts, grid_key

MAX_TRIP_MILES = 3500
MAP_POINTS = 1500


def checkpoint_miles(total, interval):
    """0, interval, 2*interval, ... and always the destination."""
    marks = [i * interval for i in range(int(total // interval) + 1)]
    if total - marks[-1] < 1 and len(marks) > 1:
        marks[-1] = total
    else:
        marks.append(total)
    return marks


def build_checkpoints(route, departure, interval):
    checkpoints = []
    for mile in checkpoint_miles(route.distance_miles, interval):
        lat, lon = point_at(route.points, route.miles, mile)
        seconds = interpolate(route.miles, route.seconds, mile)
        checkpoints.append(
            {"mile": mile, "lat": lat, "lon": lon, "eta": departure + timedelta(seconds=seconds)}
        )
    return checkpoints


def score(checkpoints, forecasts, load_lb):
    for cp in checkpoints:
        weather = conditions_at(forecasts[grid_key(cp["lat"], cp["lon"])], cp["eta"])
        if weather is None:
            raise ServiceError(
                "The trip runs past the available forecast. Pick an earlier departure.", 400
            )
        level, causes = assess(
            weather["wind_mph"], weather["rain_in_hr"], weather["snow_in_hr"], load_lb
        )
        cp.update(weather, level=level, risk=LABELS[level], causes=causes)


def summarize(checkpoints):
    """Each checkpoint stands for the road halfway to its neighbours."""
    miles = [cp["mile"] for cp in checkpoints]
    edges = [miles[0]] + [(a + b) / 2 for a, b in zip(miles, miles[1:])] + [miles[-1]]
    by_level = [0.0] * len(LABELS)
    for cp, lower, upper in zip(checkpoints, edges, edges[1:]):
        by_level[cp["level"]] += upper - lower
    total = miles[-1]
    worst = max(cp["level"] for cp in checkpoints)
    average = (
        sum(level * length for level, length in enumerate(by_level)) / total if total else worst
    )
    return {
        "miles_by_level": by_level,
        "average_risk": average,
        "max_level": worst,
        "max_wind_mph": max(cp["wind_mph"] for cp in checkpoints),
        "max_rain_in_hr": max(cp["rain_in_hr"] for cp in checkpoints),
        "max_snow_in_hr": max(cp["snow_in_hr"] for cp in checkpoints),
    }


def _explain(best, other):
    """Why `best` outranks `other`, using the first criterion that differs."""
    criteria = (
        ("No Travel miles", lambda s: s["miles_by_level"][NO_TRAVEL], 1, " mi"),
        ("Severe miles", lambda s: s["miles_by_level"][SEVERE], 1, " mi"),
        ("High miles", lambda s: s["miles_by_level"][HIGH], 1, " mi"),
        ("average risk", lambda s: s["average_risk"], 2, ""),
        ("driving time", lambda s: s["duration_hours"], 2, " h"),
    )
    for name, get, digits, unit in criteria:
        a, b = round(get(best), digits), round(get(other), digits)
        if a != b:
            return f"lower {name} than {other['name']} ({a}{unit} vs {b}{unit})"
    return f"tied with {other['name']}"


def recommend(routes):
    """Sort routes best first and describe the choice."""
    ranked = sorted(routes, key=lambda r: rank_key(r["summary"]))
    for position, route in enumerate(ranked):
        route["rank"] = position + 1
    best = ranked[0]["summary"]
    if len(ranked) == 1:
        reason = f"{best['name']} is the only route found."
    else:
        reason = f"{best['name']} is recommended: {_explain(best, ranked[1]['summary'])}."
        fastest = min((r["summary"] for r in ranked), key=lambda s: s["duration_hours"])
        extra = best["duration_hours"] - fastest["duration_hours"]
        if extra >= 0.05:
            bad = fastest["miles_by_level"]
            reason += (
                f" It takes {extra:.1f} h longer than {fastest['name']}, which has "
                f"{bad[NO_TRAVEL]:.0f} No Travel, {bad[SEVERE]:.0f} Severe and "
                f"{bad[HIGH]:.0f} High miles."
            )
    warning = None
    if best["max_level"] == NO_TRAVEL:
        warning = (
            "Every route hits No Travel conditions. Do not depart at this time; "
            "try a later departure."
        )
    elif best["max_level"] == SEVERE:
        warning = "The recommended route still has Severe conditions. Consider delaying."
    return ranked, reason, warning


def plan_trip(origin, destination, departure, load_lb, interval_miles):
    start, end = geocode(origin), geocode(destination)
    routes = get_routes(start, end, load_lb)
    if min(r.distance_miles for r in routes) > MAX_TRIP_MILES:
        raise ServiceError(f"Trips over {MAX_TRIP_MILES} miles are not supported.", 400)
    if max(r.distance_miles for r in routes) < 1:
        raise ServiceError("Origin and destination are the same place.", 400)

    sampled = [build_checkpoints(r, departure, interval_miles) for r in routes]
    everything = [cp for checkpoints in sampled for cp in checkpoints]
    forecasts = get_forecasts(
        [(cp["lat"], cp["lon"]) for cp in everything],
        departure,
        max(cp["eta"] for cp in everything),
    )

    results = []
    for index, (route, checkpoints) in enumerate(zip(routes, sampled)):
        score(checkpoints, forecasts, load_lb)
        name = f"Route {'ABC'[index]}"
        summary = summarize(checkpoints)
        summary.update(
            name=name,
            distance_miles=route.distance_miles,
            duration_hours=route.duration_seconds / 3600,
            arrival=checkpoints[-1]["eta"],
        )
        results.append(
            {
                "id": name[-1],
                "source": route.source,
                "summary": summary,
                "geometry": thin(route.points, MAP_POINTS),
                "checkpoints": checkpoints,
            }
        )

    ranked, reason, warning = recommend(results)
    notices = []
    if len(ranked) < ROUTE_COUNT:
        notices.append(f"Only {len(ranked)} distinct route(s) exist for this trip.")
    if any(r["source"] == "car" for r in ranked):
        notices.append(
            "Some routes come from a car profile: check bridge heights and weight limits."
        )
    return {
        "origin": start,
        "destination": end,
        "departure": departure,
        "routes": ranked,
        "recommendation": reason,
        "warning": warning,
        "notices": notices,
    }
