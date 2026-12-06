"""Cheapest refuelling plan along a fixed route.

Positions are miles from the start. The tank starts empty, the first purchase is
at position 0, and the vehicle arrives empty, so every mile driven is paid for.
"""
from typing import NamedTuple

from .errors import NoFeasiblePlan


class Candidate(NamedTuple):
    position: float
    price: float
    ref: object = None


class Purchase(NamedTuple):
    stop: Candidate
    gallons: float
    cost: float


def cheapest_plan(candidates, total_miles, max_range, mpg):
    """Optimal greedy solution, for candidates sorted by position.

    At each stop: if a cheaper stop (or the destination) is within range, buy just
    enough to reach it; otherwise fill up and drive to the cheapest one in range.
    """
    if not candidates or candidates[0].position > 0:
        raise NoFeasiblePlan("No fuel is available at the start of the route.")
    plan, i, fuel = [], 0, 0.0  # fuel is measured in miles of range
    while True:
        here = candidates[i]
        reach = here.position + max_range
        target = cheapest = None
        for j in range(i + 1, len(candidates)):
            other = candidates[j]
            if other.position > reach:
                break
            if other.price < here.price:
                target = j
                break
            if cheapest is None or other.price < candidates[cheapest].price:
                cheapest = j

        if target is not None:
            needed = candidates[target].position - here.position
        elif total_miles <= reach:
            needed = total_miles - here.position
        elif cheapest is not None:
            target, needed = cheapest, max_range
        else:
            raise NoFeasiblePlan(f"No fuel station within range after mile {here.position:.0f}.")

        bought = max(needed - fuel, 0.0)
        if bought > 1e-9:
            gallons = bought / mpg
            plan.append(Purchase(here, gallons, gallons * here.price))
            fuel += bought
        if target is None:
            return plan
        fuel -= candidates[target].position - here.position
        i = target


def total_cost(plan):
    return sum(p.cost for p in plan)


def plan_stops(candidates, total_miles, max_range, mpg, min_saving=0.0):
    """Cheapest plan, then drop stops that save less than `min_saving` dollars.

    With min_saving=0 the result is the mathematical minimum fuel cost.
    """
    plan = cheapest_plan(candidates, total_miles, max_range, mpg)
    while min_saving > 0 and len(plan) > 1:
        stops = [p.stop for p in plan]
        best = None
        for skip in range(1, len(stops)):  # the initial fill is never removed
            try:
                trial = cheapest_plan(stops[:skip] + stops[skip + 1:], total_miles, max_range, mpg)
            except NoFeasiblePlan:
                continue
            if best is None or total_cost(trial) < total_cost(best):
                best = trial
        if best is None or total_cost(best) - total_cost(plan) >= min_saving:
            break
        plan = best
    return plan
