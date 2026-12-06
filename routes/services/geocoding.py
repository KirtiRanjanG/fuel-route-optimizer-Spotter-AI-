"""Offline geocoding of US locations, so no external call is spent on it."""
import re
from functools import lru_cache
from typing import NamedTuple

import geonamescache
import zipcodes
from scipy.spatial import cKDTree

from .errors import PlannerError
from .geo import chord, unit_vectors


class Location(NamedTuple):
    label: str
    lat: float
    lng: float


STATE_NAMES = {
    code: info["name"] for code, info in geonamescache.GeonamesCache().get_us_states().items()
}
STATE_BY_NAME = {name.lower(): code for code, name in STATE_NAMES.items()}
STATE_BY_NAME["washington dc"] = STATE_BY_NAME["washington d.c."] = "DC"
STATE_NAMES.setdefault("DC", "District of Columbia")


def normalise(city):
    city = city.lower().strip()
    for long, short in (("saint ", "st "), ("fort ", "ft "), ("mount ", "mt ")):
        city = city.replace(long, short)
    return re.sub(r"[^a-z0-9]", "", city)


@lru_cache(maxsize=None)
def place_index():
    """{(normalised city, state): (lat, lng, population)}"""
    index = {}
    cities = geonamescache.GeonamesCache(min_city_population=500).get_cities().values()
    for city in cities:
        if city["countrycode"] != "US":
            continue
        key = (normalise(city["name"]), city["admin1code"])
        if key not in index or city["population"] > index[key][2]:
            index[key] = (city["latitude"], city["longitude"], city["population"])

    # ZIP data fills in the small places GeoNames does not list.
    grouped = {}
    for entry in zipcodes.list_all():
        if entry["lat"] and entry["long"]:
            key = (normalise(entry["city"]), entry["state"])
            grouped.setdefault(key, []).append((float(entry["lat"]), float(entry["long"])))
    for key, points in grouped.items():
        if key not in index:
            lats, lngs = zip(*points)
            index[key] = (sum(lats) / len(lats), sum(lngs) / len(lngs), 0)
    return index


@lru_cache(maxsize=None)
def _us_tree():
    return cKDTree(unit_vectors([(lat, lng) for lat, lng, _ in place_index().values()]))


def warm_up():
    _us_tree()
    zipcodes.matching("10001")


def is_in_usa(lat, lng):
    """Approximation: within 60 miles of a known US place."""
    distance, _ = _us_tree().query(unit_vectors([(lat, lng)])[0])
    return distance <= chord(60)


def geocode(text):
    """Accepts 'City, ST', 'City, State name', a 5-digit ZIP, or 'lat,lng'."""
    text = (text or "").strip()
    if not text or len(text) > 100:
        raise PlannerError("Both 'start' and 'finish' are required (max 100 characters).")

    coords = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", text)
    if coords:
        lat, lng = map(float, coords.groups())
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or not is_in_usa(lat, lng):
            raise PlannerError(f"'{text}' is not a location within the USA.")
        return Location(text, lat, lng)

    if re.fullmatch(r"\d{5}", text):
        for entry in zipcodes.matching(text):
            if entry["lat"] and entry["long"]:
                label = f"{entry['city']}, {entry['state']} {text}"
                return Location(label, float(entry["lat"]), float(entry["long"]))
        raise PlannerError(f"Unknown US ZIP code: {text}")

    parts = [p.strip() for p in text.split(",") if p.strip()]
    if parts and parts[-1].lower() in ("usa", "us", "united states"):
        parts = parts[:-1]
    if len(parts) != 2:
        raise PlannerError(f"Could not read '{text}'. Use 'City, ST', a ZIP code or 'lat,lng'.")

    city, state = parts
    code = state.upper().replace(".", "")
    code = code if code in STATE_NAMES else STATE_BY_NAME.get(state.lower())
    if not code:
        raise PlannerError(f"Unknown US state: {state}")
    name = normalise(city)
    index = place_index()
    match = index.get((name, code)) or index.get((name + "city", code))
    if not match:
        raise PlannerError(f"Unknown city: {city}, {code}")
    return Location(f"{city.title()}, {code}", match[0], match[1])
