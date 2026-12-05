"""Background tasks for the datasets app.

Route geometry is built off the request path so a dataset write returns
immediately and cannot block or conflict with the frontend. With a Redis
broker and a running worker the task is queued; in local development and tests
it runs eagerly (CELERY_TASK_ALWAYS_EAGER).
"""

from celery import shared_task

from .geometry import sync_route_geometries
from .nearby import sync_missing_nearby, sync_property_nearby


@shared_task(name="datasets.build_route_geometries")
def build_route_geometries(payload) -> dict[str, int]:
    """Upsert route lines from a dataset payload. Returns a change summary."""
    return sync_route_geometries(payload)


@shared_task(name="datasets.build_nearby_places")
def build_nearby_places(payload, force: bool = False) -> dict[str, int]:
    """Fetch and store OSM nearby places for listings that lack them.

    Runs off the request path so dataset writes and lot views never block on the
    external Overpass lookup. With ``force`` every listing is refreshed.
    """
    return sync_missing_nearby(payload, force=force)


@shared_task(name="datasets.build_nearby_for_property")
def build_nearby_for_property(property_id: str, coordinates) -> int:
    """Fetch and store nearby places for a single listing. Returns rows written."""
    return sync_property_nearby(property_id, coordinates)
