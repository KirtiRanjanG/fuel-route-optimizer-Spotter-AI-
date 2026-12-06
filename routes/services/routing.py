"""The only module that talks to an external service (OSRM)."""
from typing import NamedTuple

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import PlannerError, RoutingError

METRES_PER_MILE = 1609.344
_session = requests.Session()  # reuses the TLS connection between requests
_session.headers["User-Agent"] = "fuel-route-api/1.0"


class Route(NamedTuple):
    points: list  # [(lat, lng), ...]
    miles: float
    hours: float


def decode_polyline(encoded, precision=5):
    """Decode Google/OSRM encoded polyline format."""
    points, index, lat, lng = [], 0, 0, 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = value = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                value |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(value >> 1) if value & 1 else value >> 1)
        lat += deltas[0]
        lng += deltas[1]
        points.append((lat / 10**precision, lng / 10**precision))
    return points


def get_route(start, finish):
    """Return (Route, number_of_external_calls_made)."""
    coords = f"{start.lng:.5f},{start.lat:.5f};{finish.lng:.5f},{finish.lat:.5f}"
    key = f"route:{coords}"
    if cached := cache.get(key):
        return cached, 0

    url = f"{settings.OSRM_BASE_URL.rstrip('/')}/route/v1/driving/{coords}"
    try:
        response = _session.get(
            url,
            params={"overview": "full", "geometries": "polyline", "steps": "false"},
            timeout=settings.OSRM_TIMEOUT_SECONDS,
        )
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RoutingError("The routing service is unavailable. Please try again.") from exc

    if data.get("code") in ("NoRoute", "NoSegment"):
        raise PlannerError("No driving route exists between those locations.")
    if response.status_code != 200 or data.get("code") != "Ok":
        raise RoutingError(f"Routing service error (HTTP {response.status_code}).")

    best = data["routes"][0]
    route = Route(
        decode_polyline(best["geometry"]),
        best["distance"] / METRES_PER_MILE,
        best["duration"] / 3600,
    )
    cache.set(key, route, settings.ROUTE_CACHE_SECONDS)
    return route, 1
