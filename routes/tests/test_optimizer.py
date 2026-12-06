import random

import numpy as np
from django.test import SimpleTestCase
from scipy.optimize import linprog

from routes.services.errors import NoFeasiblePlan
from routes.services.optimizer import Candidate, cheapest_plan, plan_stops, total_cost


def linear_programme_cost(stops, total, max_range, mpg):
    """Independent solver: variables are miles of fuel bought at each stop."""
    n = len(stops)
    rows, limits = [], []
    ends = [s.position for s in stops[1:]] + [total]
    for k in range(n):
        bought = [1.0 if i <= k else 0.0 for i in range(n)]
        rows.append([-v for v in bought])
        limits.append(-ends[k])  # enough fuel to reach the next point
        rows.append(bought)
        limits.append(max_range + stops[k].position)  # tank never overflows
    result = linprog([s.price / mpg for s in stops], A_ub=np.array(rows), b_ub=limits)
    return result.fun if result.success else None


class OptimizerTests(SimpleTestCase):
    def test_short_trip_buys_once(self):
        plan = cheapest_plan([Candidate(0, 3.0)], 300, 500, 10)
        self.assertEqual(len(plan), 1)
        self.assertAlmostEqual(total_cost(plan), 90.0)

    def test_buys_only_enough_to_reach_cheaper_fuel(self):
        plan = cheapest_plan([Candidate(0, 4.0), Candidate(200, 3.0)], 600, 500, 10)
        self.assertEqual([round(p.gallons) for p in plan], [20, 40])

    def test_gap_beyond_range_is_rejected(self):
        with self.assertRaises(NoFeasiblePlan):
            cheapest_plan([Candidate(0, 3.0), Candidate(100, 3.0)], 700, 500, 10)

    def test_matches_linear_programme_on_random_routes(self):
        rng = random.Random(7)
        compared = 0
        for _ in range(400):
            total = rng.uniform(100, 3000)
            stops = [Candidate(0, rng.uniform(2.5, 5))] + sorted(
                Candidate(rng.uniform(1, total - 1), rng.uniform(2.5, 5))
                for _ in range(rng.randint(0, 25))
            )
            expected = linear_programme_cost(stops, total, 500, 10)
            if expected is None:
                with self.assertRaises(NoFeasiblePlan):
                    cheapest_plan(stops, total, 500, 10)
                continue
            self.assertAlmostEqual(total_cost(cheapest_plan(stops, total, 500, 10)), expected, places=4)
            compared += 1
        self.assertGreater(compared, 100)

    def test_min_saving_removes_trivial_stops_and_respects_range(self):
        stops = [Candidate(0, 3.0)] + [Candidate(m, 3.0 - m / 100000) for m in range(50, 1500, 50)]
        full = plan_stops(stops, 1500, 500, 10, 0)
        short = plan_stops(stops, 1500, 500, 10, 5)
        self.assertLess(len(short), len(full))
        self.assertAlmostEqual(sum(p.gallons for p in short), 150)
        marks = [p.stop.position for p in short] + [1500]
        self.assertTrue(all(b - a <= 500 for a, b in zip(marks, marks[1:])))
