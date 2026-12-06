from django.apps import AppConfig


class RoutesConfig(AppConfig):
    name = "routes"

    def ready(self):
        # Load reference data once at start-up so the first request is fast.
        from .services import geocoding, stations

        geocoding.warm_up()
        stations.load_stations()
