import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.getenv("DJANGO_DEBUG", "true").lower() == "true"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY") or ("dev-only-insecure-key" if DEBUG else "")
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")

INSTALLED_APPS = ["routes"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
DATABASES = {}  # All reference data is read-only and held in memory.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
USE_TZ = True

# OpenStreetMap's tile servers reject requests that arrive without a Referer.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# --- Application settings ----------------------------------------------------
OSRM_BASE_URL = os.getenv("OSRM_BASE_URL", "https://router.project-osrm.org")
OSRM_TIMEOUT_SECONDS = 15
ROUTE_CACHE_SECONDS = 60 * 60 * 24
VEHICLE_RANGE_MILES = 500
VEHICLE_MPG = 10
# Search widths (miles either side of the route), tried in order.
CORRIDOR_MILES = (10, 25, 50)
# An extra stop must save at least this many dollars to be worth making.
DEFAULT_MIN_SAVING = 2.0
