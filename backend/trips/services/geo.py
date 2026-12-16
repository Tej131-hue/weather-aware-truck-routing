from bisect import bisect_left
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MI = 3958.8


def haversine_mi(a, b):
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(sqrt(h))


def cumulative_miles(points):
    total = [0.0]
    for a, b in zip(points, points[1:]):
        total.append(total[-1] + haversine_mi(a, b))
    return total


def interpolate(xs, ys, x):
    """Linear interpolation of ys over increasing xs, clamped at both ends."""
    i = bisect_left(xs, x)
    if i <= 0:
        return ys[0]
    if i >= len(xs):
        return ys[-1]
    span = xs[i] - xs[i - 1]
    ratio = (x - xs[i - 1]) / span if span else 0
    return ys[i - 1] + (ys[i] - ys[i - 1]) * ratio


def point_at(points, miles, target):
    lat = interpolate(miles, [p[0] for p in points], target)
    lon = interpolate(miles, [p[1] for p in points], target)
    return (lat, lon)


def decode_polyline(encoded, precision=6):
    """Decode Google's encoded polyline format into [(lat, lon), ...]."""
    values, value, shift = [], 0, 0
    for char in encoded:
        chunk = ord(char) - 63
        value |= (chunk & 0x1F) << shift
        shift += 5
        if chunk < 0x20:
            values.append(~(value >> 1) if value & 1 else value >> 1)
            value, shift = 0, 0
    lat = lon = 0
    points = []
    for dlat, dlon in zip(values[::2], values[1::2]):
        lat, lon = lat + dlat, lon + dlon
        points.append((lat / 10**precision, lon / 10**precision))
    return points


def thin(points, max_points):
    """Evenly drop vertices, always keeping the last one."""
    if len(points) <= max_points:
        return list(points)
    step = (len(points) - 1) / (max_points - 1)
    return [points[round(i * step)] for i in range(max_points)]
