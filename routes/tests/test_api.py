from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import SimpleTestCase

from routes.services.errors import PlannerError
from routes.services.geocoding import geocode
from routes.services.routing import decode_polyline


def encode_polyline(points):
    out, previous = [], (0, 0)
    for point in points:
        current = tuple(round(v * 1e5) for v in point)
        for now, before in zip(current, previous):
            value = (now - before) << 1
            value = ~value if value < 0 else value
            while value >= 0x20:
                out.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            out.append(chr(value + 63))
        previous = current
    return "".join(out)


def fake_osrm():
    """A stand-in New York -> Chicago response, so tests need no network."""
    points = [(40.7128, -74.0060), (40.99, -75.19), (40.91, -77.78), (41.10, -80.65),
              (41.65, -83.54), (41.68, -86.25), (41.8781, -87.6298)]
    body = {"code": "Ok", "routes": [{
        "geometry": encode_polyline(points), "distance": 790 * 1609.344, "duration": 45000}]}
    return Mock(status_code=200, json=Mock(return_value=body))


class GeocodingTests(SimpleTestCase):
    def test_accepted_formats(self):
        for text in ("Chicago, IL", "chicago, illinois", "60601", "41.88,-87.63"):
            self.assertAlmostEqual(geocode(text).lat, 41.88, delta=0.2, msg=text)

    def test_rejects_places_outside_the_usa(self):
        for text in ("London, UK", "51.5,-0.12", "nowhere", ""):
            with self.assertRaises(PlannerError, msg=text):
                geocode(text)

    def test_polyline_decoding(self):
        # Example from the published format description.
        self.assertEqual(decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@"),
                         [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])


@patch("routes.services.routing._session.get", side_effect=lambda *a, **k: fake_osrm())
class ApiTests(SimpleTestCase):
    query = {"start": "New York, NY", "finish": "Chicago, IL"}

    def setUp(self):
        cache.clear()

    def test_plan_is_complete_and_consistent(self, get):
        data = self.client.get("/api/route/", self.query).json()
        summary, stops = data["summary"], data["fuel_stops"]
        self.assertEqual(summary["total_gallons"], 79.0)
        self.assertAlmostEqual(sum(s["cost"] for s in stops), summary["total_fuel_cost_usd"], delta=0.05)
        self.assertGreaterEqual(len(stops), 2)  # 790 miles exceeds one tank
        self.assertIn("route_geojson", data)

    def test_only_one_external_call_including_the_map(self, get):
        data = self.client.get("/api/route/", self.query).json()
        page = self.client.get(data["map_url"])
        self.assertContains(page, "leaflet")
        self.assertEqual(get.call_count, 1)
        self.assertEqual(data["external_api_calls"], 1)

    def test_post_and_hidden_geometry(self, get):
        response = self.client.post("/api/route/", {**self.query, "include_geometry": False},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("route_geojson", response.json())

    def test_start_without_a_nearby_station(self, get):
        # The price list has nothing close to Los Angeles.
        points = [(34.0522, -118.2437), (33.6803, -116.1739), (33.4484, -112.0740)]
        body = {"code": "Ok", "routes": [{
            "geometry": encode_polyline(points), "distance": 375 * 1609.344, "duration": 20000}]}
        get.side_effect = lambda *a, **k: Mock(status_code=200, json=Mock(return_value=body))
        data = self.client.get("/api/route/", {"start": "Los Angeles, CA", "finish": "Phoenix, AZ"}).json()
        self.assertTrue(data["fuel_stops"][0]["price_is_estimated"])
        self.assertEqual(data["summary"]["total_gallons"], 37.5)
        self.assertLess(data["summary"]["total_fuel_cost_usd"], 37.5 * 7)

    def test_bad_input(self, get):
        for query in ({}, {**self.query, "start": "Paris, France"}, {**self.query, "min_saving": "nan"}):
            self.assertEqual(self.client.get("/api/route/", query).status_code, 400)
        get.assert_not_called()

    def test_routing_outage(self, get):
        get.side_effect = lambda *a, **k: Mock(status_code=500, json=Mock(side_effect=ValueError))
        self.assertEqual(self.client.get("/api/route/", self.query).status_code, 502)
