"""Discover and store neighbourhood places near a listing from OpenStreetMap.

The frontend used to call the Overpass API live on every lot view, which was
slow. Here the backend fetches each listing's nearby amenities once and stores
them as ``NearbyPlace`` rows, so the map reads them instantly. The classifier,
categories, search radius, and per-category cap mirror the frontend's old
``src/lib/nearby.ts`` so the stored data matches what the UI expected.

Frontend/dataset coordinates are ``[latitude, longitude]`` pairs; PostGIS points
use ``(longitude, latitude)``. Conversion happens here, at the boundary.
"""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta

from django.contrib.gis.geos import GEOSException, Point
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import NearbyFetch, NearbyPlace

# Overpass mirrors, tried in order until one answers.
OVERPASS_ENDPOINTS = (
    ("https://ovp.dresel.systems/api-as/interpreter", 10),
    ("https://overpass.private.coffee/api/interpreter", 4),
    ("https://overpass-api.de/api/interpreter", 4),
)
# Search radius and per-category cap. 1.5 km balances useful provincial results
# to the lot; the per-category cap keeps dense urban results manageable.
RADIUS_M = 1500
PER_CATEGORY = 6

CATEGORIES = ("school", "transport", "dining", "cafe", "groceries", "health", "finance")


def classify(tags: dict) -> tuple[str, str] | None:
    """Map an OSM element's tags to ``(category, subtype)``, or ``None`` to drop."""
    amenity = tags.get("amenity")
    shop = tags.get("shop")
    if amenity == "cafe":
        return ("cafe", "Cafe")
    if amenity == "restaurant":
        return ("dining", _humanize(tags.get("cuisine", "restaurant")))
    if amenity == "fast_food":
        return ("dining", "Fast Food")
    if amenity == "bank":
        return ("finance", "Bank")
    if amenity == "atm":
        return ("finance", "ATM")
    if amenity == "pharmacy":
        return ("health", "Pharmacy")
    if amenity == "hospital":
        return ("health", "Hospital")
    if amenity in ("clinic", "doctors"):
        return ("health", "Clinic")
    if amenity == "school":
        return ("school", "School")
    if amenity == "kindergarten":
        return ("school", "Preschool")
    if amenity == "college":
        return ("school", "College")
    if amenity == "university":
        return ("school", "University")
    if amenity == "bus_station":
        return ("transport", "Bus station")
    if tags.get("highway") == "bus_stop":
        return ("transport", "Bus stop")
    if tags.get("railway") == "station":
        return ("transport", "Station")
    if shop == "supermarket":
        return ("groceries", "Supermarket")
    if shop == "convenience":
        return ("groceries", "Convenience")
    if shop in ("grocery", "greengrocer"):
        return ("groceries", "Grocery")
    return None


def _humanize(value: str) -> str:
    return " ".join(part.capitalize() for part in str(value).replace("-", " ").split("_")).strip()


def distance_meters(a: tuple[float, float], b: tuple[float, float]) -> int:
    """Metres between two ``(lat, lng)`` points (equirectangular approximation)."""
    radius = 6_371_000
    mean_lat = math.radians((a[0] + b[0]) / 2)
    d_lat = math.radians(b[0] - a[0])
    d_lng = math.radians(b[1] - a[1]) * math.cos(mean_lat)
    return round(math.sqrt(d_lat * d_lat + d_lng * d_lng) * radius)


def _coordinates(value) -> tuple[float, float] | None:
    """Return a ``(lat, lng)`` tuple from a ``[lat, lng]`` pair, or ``None``."""
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        return None
    try:
        return (float(value[0]), float(value[1]))
    except (TypeError, ValueError):
        return None


def _overpass_query(lat: float, lng: float) -> str:
    around = f"(around:{RADIUS_M},{lat},{lng})"
    # Four regex selectors are materially faster and less likely to time out
    # than repeating one nwr scan for every individual tag value.
    amenities = "|".join(
        (
            "school", "kindergarten", "college", "university", "cafe",
            "restaurant", "fast_food", "bank", "atm", "pharmacy", "hospital",
            "clinic", "doctors", "bus_station",
        )
    )
    shops = "supermarket|convenience|grocery|greengrocer"
    nodes = (
        f'nwr[amenity~"^({amenities})$"]{around};'
        f"nwr[highway=bus_stop]{around};"
        f"nwr[railway=station]{around};"
        f'nwr[shop~"^({shops})$"]{around};'
    )
    limit = PER_CATEGORY * len(CATEGORIES) * 3
    return f"[out:json][timeout:5];({nodes});out center {limit};"


def fetch_overpass_elements(lat: float, lng: float) -> list[dict] | None:
    """Fetch OSM elements near a point; ``None`` means every mirror failed."""
    body = urllib.parse.urlencode({"data": _overpass_query(lat, lng)}).encode()
    for endpoint, timeout_s in OVERPASS_ENDPOINTS:
        request = urllib.request.Request(
            endpoint,
            data=body,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "smart-property-solutions-backend/1.0 (nearby places)",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout_s) as response:
                payload = json.loads(response.read().decode())
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            continue
        elements = payload.get("elements")
        if isinstance(elements, list):
            return elements
    return None


def _places_from_elements(elements: list[dict], origin: tuple[float, float]) -> list[dict]:
    """Classify, de-duplicate, and cap OSM nodes into place dicts, nearest first."""
    by_category: dict[str, list[dict]] = {category: [] for category in CATEGORIES}
    seen: set[str] = set()
    for element in elements:
        center = element.get("center") if isinstance(element.get("center"), dict) else {}
        lat = element.get("lat", center.get("lat"))
        lon = element.get("lon", center.get("lon"))
        tags = element.get("tags")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            continue
        if not isinstance(tags, dict):
            continue
        match = classify(tags)
        if match is None:
            continue
        category, subtype = match
        name = (tags.get("name") or "").strip() or f"{subtype} (unnamed)"
        key = f"{category}:{name.lower()}"
        if key in seen:
            continue
        seen.add(key)
        by_category[category].append(
            {
                "external_id": f"osm-{element.get('id')}",
                "name": name[:200],
                "category": category,
                "subtype": subtype[:80],
                "lat": float(lat),
                "lng": float(lon),
                "distance_m": distance_meters(origin, (float(lat), float(lon))),
            }
        )

    places: list[dict] = []
    for category in CATEGORIES:
        ranked = sorted(by_category[category], key=lambda place: place["distance_m"])
        places.extend(ranked[:PER_CATEGORY])
    return places


@transaction.atomic
def _store_places(property_id: str, places: list[dict]) -> int:
    """Replace a listing's stored nearby places with ``places``. Returns count."""
    NearbyPlace.objects.filter(property_id=property_id).delete()
    rows = []
    for place in places:
        try:
            point = Point(place["lng"], place["lat"], srid=4326)
        except (GEOSException, ValueError, TypeError):
            continue
        rows.append(
            NearbyPlace(
                property_id=property_id,
                external_id=place["external_id"],
                name=place["name"],
                category=place["category"],
                subtype=place["subtype"],
                point=point,
                distance_m=place["distance_m"],
                source="osm",
            )
        )
    NearbyPlace.objects.bulk_create(rows, ignore_conflicts=True)
    return len(rows)


def sync_property_nearby(property_id: str, coordinates) -> int:
    """Fetch and store nearby places for one listing. Returns rows written.

    A failed or empty Overpass lookup leaves any existing rows untouched and
    returns 0, so a transient outage never wipes good data.
    """
    origin = _coordinates(coordinates)
    if not property_id or origin is None:
        return 0
    center = Point(origin[1], origin[0], srid=4326)
    state, _ = NearbyFetch.objects.get_or_create(
        property_id=property_id,
        defaults={"center": center, "radius_m": RADIUS_M},
    )
    state.center = center
    state.radius_m = RADIUS_M
    state.status = "pending"
    state.attempts = F("attempts") + 1
    state.retry_after = None
    state.save()
    elements = fetch_overpass_elements(origin[0], origin[1])
    if elements is None:
        NearbyFetch.objects.filter(pk=state.pk).update(
            status="failed",
            retry_after=timezone.now() + timedelta(minutes=5),
            completed_at=timezone.now(),
        )
        return 0
    places = _places_from_elements(elements, origin)
    if not places:
        NearbyPlace.objects.filter(property_id=property_id).delete()
        NearbyFetch.objects.filter(pk=state.pk).update(
            status="empty",
            retry_after=None,
            completed_at=timezone.now(),
        )
        return 0
    written = _store_places(property_id, places)
    NearbyFetch.objects.filter(pk=state.pk).update(
        status="ready",
        retry_after=None,
        completed_at=timezone.now(),
    )
    return written


def properties_needing_nearby(payload, force: bool = False) -> list[tuple[str, list]]:
    """Return ``(property_id, coordinates)`` for listings that need a sync.

    With ``force`` every listing is returned; otherwise only those with no
    stored nearby places yet.
    """
    properties = payload.get("properties") if isinstance(payload, dict) else None
    if not isinstance(properties, list):
        return []

    candidates: list[tuple[str, list]] = []
    for listing in properties:
        if not isinstance(listing, dict):
            continue
        property_id = listing.get("id")
        coordinates = listing.get("coordinates")
        if not isinstance(property_id, str) or not property_id:
            continue
        if _coordinates(coordinates) is None:
            continue
        candidates.append((property_id, coordinates))

    if force:
        return candidates

    property_ids = [pid for pid, _ in candidates]
    existing = set(
        NearbyPlace.objects.filter(property_id__in=property_ids).values_list(
            "property_id", flat=True
        )
    )
    existing.update(
        NearbyFetch.objects.filter(property_id__in=property_ids, status="empty").values_list(
            "property_id", flat=True
        )
    )
    return [(pid, coords) for pid, coords in candidates if pid not in existing]


def sync_missing_nearby(payload, force: bool = False) -> dict[str, int]:
    """Fetch nearby places for every listing that lacks them. Returns a summary."""
    summary = {"listings": 0, "places": 0}
    for property_id, coordinates in properties_needing_nearby(payload, force=force):
        written = sync_property_nearby(property_id, coordinates)
        if written:
            summary["listings"] += 1
            summary["places"] += written
    return summary
