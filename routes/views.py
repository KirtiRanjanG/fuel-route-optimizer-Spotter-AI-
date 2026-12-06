import json
import math
import time
from urllib.parse import urlencode

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_http_methods

from .services.errors import PlannerError
from .services.planner import build_plan


def _parameters(request):
    if request.method == "GET":
        return request.GET
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        raise PlannerError("Request body must be valid JSON.")
    if not isinstance(body, dict):
        raise PlannerError("Request body must be a JSON object.")
    return body


def _plan_from(params):
    start, finish = params.get("start"), params.get("finish")
    if not isinstance(start, str) or not isinstance(finish, str):
        raise PlannerError("Both 'start' and 'finish' are required.")
    try:
        min_saving = float(params.get("min_saving", settings.DEFAULT_MIN_SAVING))
    except (TypeError, ValueError):
        raise PlannerError("'min_saving' must be a number.")
    if not math.isfinite(min_saving) or min_saving < 0:
        raise PlannerError("'min_saving' must be zero or more.")
    return build_plan(start, finish, min_saving)


# No CSRF middleware is installed: the API is stateless and uses no cookies.
@require_http_methods(["GET", "POST"])
def route_plan(request):
    began = time.perf_counter()
    try:
        params = _parameters(request)
        result = _plan_from(params)
    except PlannerError as exc:
        return JsonResponse({"error": str(exc)}, status=exc.status)

    query = {k: params[k] for k in ("start", "finish", "min_saving") if k in params}
    map_url = request.build_absolute_uri(f"{reverse('route-map')}?{urlencode(query)}")
    geometry = result.pop("route_geojson")
    result["map_url"] = map_url
    result["response_time_ms"] = round((time.perf_counter() - began) * 1000)
    if str(params.get("include_geometry", "true")).lower() != "false":
        result["route_geojson"] = geometry
    return JsonResponse(result)


@require_GET
def route_map(request):
    try:
        result = _plan_from(request.GET)
    except PlannerError as exc:
        return render(request, "routes/map.html", {"error": str(exc)}, status=exc.status)
    return render(request, "routes/map.html", {"plan": result})
