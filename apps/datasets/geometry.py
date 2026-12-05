"""Sync the dataset blob's listing polygons into normalized PostGIS geometry.

Frontend and dataset coordinates are ``[latitude, longitude]`` pairs. PostGIS /
GeoJSON use ``(longitude, latitude)`` with SRID 4326, so conversion happens
here, at the boundary, and nowhere else.
"""

from __future__ import annotations

from django.contrib.gis.geos import GEOSException, LineString, Polygon

from .models import LotGeometry, RouteGeometry


def polygon_from_points(points) -> Polygon | None:
    """Build a closed WGS84 ``Polygon`` from ``[[lat, lng], ...]`` points."""
    if not isinstance(points, list) or len(points) < 3:
        return None
    ring: list[tuple[float, float]] = []
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            return None
        try:
            lat = float(point[0])
            lng = float(point[1])
        except (TypeError, ValueError):
            return None
        # GeoJSON/PostGIS order is (lng, lat).
        ring.append((lng, lat))
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    if len(ring) < 4:
        return None
    try:
        return Polygon(ring, srid=4326)
    except (GEOSException, ValueError, TypeError):
        return None


def sync_lot_geometries(payload) -> dict[str, int]:
    """Upsert one ``LotGeometry`` per listing and drop geometries that are gone.

    Returns a small summary so callers can log how many rows changed. A listing
    with an unusable polygon is skipped (and its stale geometry removed) rather
    than aborting the whole save; the blob remains the source of truth.
    """
    properties = payload.get("properties") if isinstance(payload, dict) else None
    if not isinstance(properties, list):
        properties = []

    seen: set[str] = set()
    written = 0
    for listing in properties:
        if not isinstance(listing, dict):
            continue
        listing_id = listing.get("id")
        if not isinstance(listing_id, str) or not listing_id:
            continue
        polygon = polygon_from_points(listing.get("polygon"))
        if polygon is None:
            continue
        title = listing.get("title")
        LotGeometry.objects.update_or_create(
            listing_id=listing_id,
            defaults={
                "geom": polygon,
                "title": title if isinstance(title, str) else "",
            },
        )
        seen.add(listing_id)
        written += 1

    removed, _ = LotGeometry.objects.exclude(listing_id__in=seen).delete()
    return {"written": written, "removed": removed}


def _point_from_coordinates(coordinates) -> tuple[float, float] | None:
    """Return a ``(lng, lat)`` tuple from a ``[lat, lng]`` pair, or ``None``."""
    if not isinstance(coordinates, (list, tuple)) or len(coordinates) != 2:
        return None
    try:
        lat = float(coordinates[0])
        lng = float(coordinates[1])
    except (TypeError, ValueError):
        return None
    return (lng, lat)


def sync_route_geometries(payload) -> dict[str, int]:
    """Upsert one ``RouteGeometry`` line per saved route and drop stale ones.

    For each ``route`` link, the line runs from the listing's map point to the
    destination's point. A route that references a missing listing or
    destination, or that has unusable coordinates, is skipped (and any stale
    geometry removed). The blob remains the source of truth for the link itself.
    """
    if not isinstance(payload, dict):
        payload = {}

    properties = payload.get("properties")
    destinations = payload.get("destinations")
    routes = payload.get("routes")
    properties = properties if isinstance(properties, list) else []
    destinations = destinations if isinstance(destinations, list) else []
    routes = routes if isinstance(routes, list) else []

    property_points: dict[str, tuple[float, float]] = {}
    property_titles: dict[str, str] = {}
    for listing in properties:
        if not isinstance(listing, dict):
            continue
        listing_id = listing.get("id")
        point = _point_from_coordinates(listing.get("coordinates"))
        if isinstance(listing_id, str) and listing_id and point is not None:
            property_points[listing_id] = point
            title = listing.get("title")
            property_titles[listing_id] = title if isinstance(title, str) else ""

    destination_points: dict[str, tuple[float, float]] = {}
    destination_names: dict[str, str] = {}
    for destination in destinations:
        if not isinstance(destination, dict):
            continue
        destination_id = destination.get("id")
        point = _point_from_coordinates(destination.get("coordinates"))
        if isinstance(destination_id, str) and destination_id and point is not None:
            destination_points[destination_id] = point
            name = destination.get("name")
            destination_names[destination_id] = name if isinstance(name, str) else ""

    seen: set[tuple[str, str]] = set()
    written = 0
    for route in routes:
        if not isinstance(route, dict):
            continue
        property_id = route.get("propertyId")
        destination_id = route.get("destinationId")
        if not isinstance(property_id, str) or not isinstance(destination_id, str):
            continue
        start = property_points.get(property_id)
        end = destination_points.get(destination_id)
        if start is None or end is None or start == end:
            continue
        try:
            line = LineString(start, end, srid=4326)
        except (GEOSException, ValueError, TypeError):
            continue
        label = " to ".join(
            part
            for part in (
                property_titles.get(property_id, ""),
                destination_names.get(destination_id, ""),
            )
            if part
        )
        RouteGeometry.objects.update_or_create(
            property_id=property_id,
            destination_id=destination_id,
            defaults={"geom": line, "title": label[:200]},
        )
        seen.add((property_id, destination_id))
        written += 1

    stale_ids = [
        route.id
        for route in RouteGeometry.objects.all()
        if (route.property_id, route.destination_id) not in seen
    ]
    removed = 0
    if stale_ids:
        removed, _ = RouteGeometry.objects.filter(id__in=stale_ids).delete()
    return {"written": written, "removed": removed}
