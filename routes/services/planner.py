"""Ties geocoding, routing, station matching and optimisation together."""
import numpy as np
from django.conf import settings
from scipy.spatial import cKDTree

from .errors import NoFeasiblePlan, PlannerError
from .geo import chord, chord_to_miles, segment_miles, unit_vectors
from .geocoding import geocode
from .optimizer import Candidate, Purchase, plan_stops, total_cost
from .routing import get_route
from .stations import load_stations

SAMPLE_MILES = 1.0
START_SEARCH_MILES = (15, 30, 60)
UNPRICED = 1e9  # makes the optimiser buy as little as possible at that point


def sample_route(route):
    """Evenly spaced points along the route, with their mile markers."""
    points = np.asarray(route.points, dtype=float)
    along = np.concatenate(([0.0], np.cumsum(segment_miles(points))))
    if along[-1] == 0:
        return points[:1], np.zeros(1)
    count = int(along[-1] / SAMPLE_MILES) + 2
    marks = np.linspace(0, along[-1], count)
    sampled = np.column_stack([np.interp(marks, along, points[:, k]) for k in (0, 1)])
    # Rescale so mile markers agree with the routing engine's driving distance.
    return sampled, marks * (route.miles / along[-1])


def stations_along(index, sampled, marks, corridor):
    """[(station row, mile marker, miles off route)] within the corridor."""
    distance, nearest = cKDTree(unit_vectors(sampled)).query(
        index.vectors, distance_upper_bound=chord(corridor)
    )
    return [
        (index.rows[i], float(marks[nearest[i]]), float(chord_to_miles(distance[i])))
        for i in np.flatnonzero(np.isfinite(distance))
    ]


def start_station(index, start):
    """(cheapest station near the origin, miles away), or None if there is none."""
    origin = unit_vectors([(start.lat, start.lng)])[0]
    for radius in START_SEARCH_MILES:
        if found := index.tree.query_ball_point(origin, chord(radius)):
            best = min(found, key=lambda i: index.rows[i]["price"])
            off = chord_to_miles(np.linalg.norm(index.vectors[best] - origin))
            return index.rows[best], float(off)
    return None


def build_candidates(along, nearby, total_miles):
    """Candidates for the optimiser, plus the price paid for the initial fill.

    The price list has gaps (e.g. nothing within 100 miles of Los Angeles). When
    no station is near the origin, only enough fuel to reach the first station on
    the route is bought at the start, priced from the stations around that point.
    """
    ahead = sorted(
        (
            Candidate(mile, row["price"], (row, off))
            for row, mile, off in along
            if 0 < mile < total_miles and not (nearby and row is nearby[0])
        ),
        key=lambda c: (c.position, c.price),
    )
    if nearby:
        row, off = nearby
        return [Candidate(0.0, row["price"], (row, off))] + ahead, row["price"]
    if not ahead:
        raise NoFeasiblePlan("No fuel station found along the route.")
    reference = min(
        (c for c in ahead if c.position <= ahead[0].position + 50), key=lambda c: c.price
    )
    return [Candidate(0.0, UNPRICED, reference.ref)] + ahead, reference.price


def build_plan(start_text, finish_text, min_saving):
    start, finish = geocode(start_text), geocode(finish_text)
    if (start.lat, start.lng) == (finish.lat, finish.lng):
        raise PlannerError("Start and finish are the same location.")
    index = load_stations()
    if index is None:
        raise NoFeasiblePlan("Station data missing: run 'python manage.py build_stations'.")

    route, api_calls = get_route(start, finish)
    sampled, marks = sample_route(route)
    nearby = start_station(index, start)

    failure = None
    for corridor in settings.CORRIDOR_MILES:
        try:
            candidates, initial_price = build_candidates(
                stations_along(index, sampled, marks, corridor), nearby, route.miles
            )
            plan = plan_stops(
                candidates, route.miles, settings.VEHICLE_RANGE_MILES,
                settings.VEHICLE_MPG, min_saving,
            )
            break
        except NoFeasiblePlan as exc:
            failure = exc
    else:
        raise failure

    # Charge the initial fill at its real price (see build_candidates).
    first = plan[0]
    plan[0] = Purchase(
        first.stop._replace(price=initial_price), first.gallons, first.gallons * initial_price
    )

    stops = []
    for number, purchase in enumerate(plan, 1):
        row, off = purchase.stop.ref
        estimated = number == 1 and not nearby
        stops.append({
            "stop": number,
            "name": "Initial fuel at start (estimated price)" if estimated else row["name"],
            "address": f"Price taken from {row['name']}" if estimated else row["address"],
            "city": row["city"],
            "state": row["state"],
            "lat": start.lat if estimated else row["lat"],
            "lng": start.lng if estimated else row["lng"],
            "mile_marker": round(purchase.stop.position, 1),
            "approx_miles_off_route": 0.0 if estimated else round(off, 1),
            "price_per_gallon": round(purchase.stop.price, 3),
            "gallons": round(purchase.gallons, 2),
            "cost": round(purchase.cost, 2),
            "price_is_estimated": estimated,
        })

    gallons = sum(p.gallons for p in plan)
    return {
        "start": start._asdict(),
        "finish": finish._asdict(),
        "summary": {
            "distance_miles": round(route.miles, 1),
            "duration_hours": round(route.hours, 1),
            "total_gallons": round(gallons, 2),
            "total_fuel_cost_usd": round(total_cost(plan), 2),
            "average_price_per_gallon": round(total_cost(plan) / gallons, 3),
            "number_of_fuel_stops": len(stops),
        },
        "fuel_stops": stops,
        "assumptions": {
            "max_range_miles": settings.VEHICLE_RANGE_MILES,
            "miles_per_gallon": settings.VEHICLE_MPG,
            "tank": "Starts empty (stop 1 is the initial fill near the origin) and arrives empty.",
            "station_locations": "City-level coordinates; detour fuel is not included.",
            "search_corridor_miles": corridor,
            "min_saving_per_extra_stop_usd": min_saving,
        },
        "external_api_calls": api_calls,
        # Thinned to about one point per mile to keep the response small.
        "route_geojson": {
            "type": "LineString",
            "coordinates": [[round(lng, 5), round(lat, 5)] for lat, lng in sampled.tolist()],
        },
    }
