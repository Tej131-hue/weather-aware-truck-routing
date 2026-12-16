import re

from django.conf import settings
from django.core.cache import cache

from .errors import ServiceError
from .http import request_json

_COORDS = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$")


def _nominatim(query):
    hits = request_json(
        "GET",
        f"{settings.NOMINATIM_URL}/search",
        "Geocoder",
        retries=1,
        params={"q": query, "format": "jsonv2", "limit": 1},
    )
    if not hits:
        return None
    return float(hits[0]["lat"]), float(hits[0]["lon"]), hits[0]["display_name"]


def _photon(query):
    features = request_json(
        "GET",
        f"{settings.PHOTON_URL}/api",
        "Geocoder",
        retries=1,
        params={"q": query, "limit": 1},
    ).get("features")
    if not features:
        return None
    lon, lat = features[0]["geometry"]["coordinates"]
    props = features[0]["properties"]
    label = ", ".join(filter(None, (props.get(k) for k in ("name", "state", "country"))))
    return lat, lon, label or query


def geocode(query):
    """Resolve an address or a 'lat, lon' pair to {lat, lon, label}."""
    match = _COORDS.match(query)
    if match:
        lat, lon = float(match[1]), float(match[2])
        if not (-85 <= lat <= 85 and -180 <= lon <= 180):
            raise ServiceError("Coordinates are out of range.", 400)
        return {"lat": lat, "lon": lon, "label": query.strip()}

    key = "geo:" + re.sub(r"\W+", "-", query.lower())
    if cached := cache.get(key):
        return cached

    failure = None
    for provider in (_nominatim, _photon):
        try:
            result = provider(query)
        except ServiceError as exc:
            failure = exc
            continue
        if result:
            place = dict(zip(("lat", "lon", "label"), result))
            cache.set(key, place, 86400)
            return place
    if failure:
        raise failure
    raise ServiceError(f"Could not find a place called '{query}'.", 400)
