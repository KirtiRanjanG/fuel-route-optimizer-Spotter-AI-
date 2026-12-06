"""Small vectorised geography helpers."""
import numpy as np

EARTH_RADIUS_MILES = 3958.8


def unit_vectors(latlng):
    """(n, 2) degrees -> (n, 3) points on the unit sphere, for KD-tree searches."""
    lat, lng = np.radians(np.asarray(latlng, dtype=float)).T
    return np.column_stack((np.cos(lat) * np.cos(lng), np.cos(lat) * np.sin(lng), np.sin(lat)))


def chord(miles):
    """Straight-line distance on the unit sphere for a surface distance."""
    return 2 * np.sin(miles / EARTH_RADIUS_MILES / 2)


def chord_to_miles(value):
    return 2 * np.arcsin(np.clip(value / 2, 0, 1)) * EARTH_RADIUS_MILES


def segment_miles(latlng):
    """Length of each segment of a polyline."""
    vectors = unit_vectors(latlng)
    return chord_to_miles(np.linalg.norm(np.diff(vectors, axis=0), axis=1))
