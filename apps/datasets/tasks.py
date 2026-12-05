"""Derived-data builders for the datasets app.

These rebuild the PostGIS route geometry and the OpenStreetMap "nearby places"
cache from a dataset payload. They run **synchronously** on the request path.
At current scale (low traffic, little geoprocessing) a dataset write can afford
to build its derived data inline, so there is no broker or worker to operate.

If write latency ever becomes a problem, these are the three units of work to
move back onto a queue (see the archived Celery wiring in git history).
"""

from .geometry import sync_route_geometries
from .nearby import sync_missing_nearby, sync_property_nearby


def build_route_geometries(payload) -> dict[str, int]:
    """Upsert route lines from a dataset payload. Returns a change summary."""
    return sync_route_geometries(payload)


def build_nearby_places(payload, force: bool = False) -> dict[str, int]:
    """Fetch and store OSM nearby places for listings that lack them.

    With ``force`` every listing is refreshed.
    """
    return sync_missing_nearby(payload, force=force)


def build_nearby_for_property(property_id: str, coordinates) -> int:
    """Fetch and store nearby places for a single listing. Returns rows written."""
    return sync_property_nearby(property_id, coordinates)
