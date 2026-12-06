# Fuel Route API (Django 6.1)

Give it a start and finish in the USA. It returns the driving route, cost-effective
fuel stops, the total fuel cost and a link to an interactive map.
Vehicle: 500 mile range, 10 miles per gallon.

## Run it

Needs Python 3.12 or newer.

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py test
python manage.py runserver
```

No API key, database or migrations are needed.

## Use it

    GET http://127.0.0.1:8000/api/route/?start=New York, NY&finish=Chicago, IL

| Parameter | Meaning |
|---|---|
| `start`, `finish` | `City, ST`, `City, State name`, 5-digit ZIP, or `lat,lng` |
| `min_saving` | Dollars an extra stop must save to be worthwhile (default 2; 0 = pure cheapest) |
| `include_geometry` | `false` hides the route coordinates (easier to read in Postman) |

`POST /api/route/` accepts the same fields as JSON. Open the returned `map_url`
in a browser to see the map. Import `postman_collection.json` for ready requests.

## How it works

1. **Geocoding is offline** (GeoNames and ZIP data bundled with Python packages).
2. **One external call** per new route, to the free [OSRM](https://project-osrm.org/) server.
   Results are cached for 24 hours, so repeats and the map page make no call.
3. **Stations are preprocessed** into `data/stations.csv` and held in memory.
   A KD-tree finds those within 10 miles of the route (widened to 25 or 50 if needed).
4. **Optimiser:** at each stop, if cheaper fuel is within range, buy just enough to
   reach it; otherwise fill up and go to the cheapest stop in range. This gives the
   minimum cost for a fixed route, and a test checks it against a linear programme.
   Stops that save less than `min_saving` are then removed (a heuristic).

## Assumptions and limits

- The tank starts empty and arrives empty, so the total covers the whole trip.
- The price file has no coordinates, so stations sit at their city centre.
  Off-route distances are approximate and detour fuel is not counted.
- Where no station is within 60 miles of the start (e.g. Los Angeles), the fuel to
  reach the first station is priced from stations there (`price_is_estimated`).
- Only US rows are used. A truck stop listed more than once keeps its lowest price.
- The public OSRM server is for light use. Set `OSRM_BASE_URL` to use another.
- Settings default to development mode. For deployment set `DJANGO_DEBUG=false`,
  `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS`.

To rebuild station data after changing prices: `python manage.py build_stations`.
