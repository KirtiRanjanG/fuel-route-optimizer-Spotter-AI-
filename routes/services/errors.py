class PlannerError(Exception):
    """An error that is safe to show to the API client."""

    status = 400


class RoutingError(PlannerError):
    status = 502


class NoFeasiblePlan(PlannerError):
    status = 422
