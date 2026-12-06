"""Turn the supplied price list into data/stations.csv with coordinates."""
import csv

from django.conf import settings
from django.core.management.base import BaseCommand

from routes.services.geocoding import STATE_NAMES, normalise, place_index
from routes.services.stations import STATIONS_FILE, load_stations


class Command(BaseCommand):
    help = "Geocode the fuel price CSV (offline) into data/stations.csv"

    def handle(self, *args, **options):
        index = place_index()
        stations, skipped = {}, 0
        with open(settings.BASE_DIR / "data" / "fuel-prices.csv", newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                city, state = row["City"].strip(), row["State"].strip()
                match = index.get((normalise(city), state))
                if state not in STATE_NAMES or not match:
                    skipped += 1  # Canadian rows (or a city we cannot place)
                    continue
                key = (row["OPIS Truckstop ID"], normalise(city), state)
                price = float(row["Retail Price"])
                # A truck stop listed more than once keeps its lowest price.
                if key not in stations or price < stations[key]["price"]:
                    stations[key] = {
                        "id": row["OPIS Truckstop ID"],
                        "name": row["Truckstop Name"].strip(),
                        "address": " ".join(row["Address"].split()),
                        "city": city,
                        "state": state,
                        "price": price,
                        "lat": round(match[0], 5),
                        "lng": round(match[1], 5),
                    }
        with open(STATIONS_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(next(iter(stations.values()))))
            writer.writeheader()
            writer.writerows(stations.values())
        load_stations.cache_clear()
        self.stdout.write(f"Wrote {len(stations)} stations; skipped {skipped} non-US or unplaced rows.")
