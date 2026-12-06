"""In-memory fuel station index."""
import csv
from functools import lru_cache

import numpy as np
from django.conf import settings
from scipy.spatial import cKDTree

from .geo import unit_vectors

STATIONS_FILE = settings.BASE_DIR / "data" / "stations.csv"


class StationIndex:
    def __init__(self, rows):
        self.rows = rows
        self.latlng = np.array([(r["lat"], r["lng"]) for r in rows])
        self.vectors = unit_vectors(self.latlng)
        self.tree = cKDTree(self.vectors)


@lru_cache(maxsize=None)
def load_stations():
    if not STATIONS_FILE.exists():
        # Lets `build_stations` run on a fresh checkout without the file.
        return None
    with open(STATIONS_FILE, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        for field in ("price", "lat", "lng"):
            row[field] = float(row[field])
    return StationIndex(rows)
