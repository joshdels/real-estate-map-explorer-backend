from django.contrib.gis.db import models as gis_models
from django.db import models


class AppDataset(models.Model):
    payload = models.JSONField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "application dataset"

    def __str__(self):
        return f"Dataset updated {self.updated_at:%Y-%m-%d %H:%M:%S}"


class LotGeometry(gis_models.Model):
    """Normalized PostGIS geometry for a single listing boundary.

    The whole-dataset blob still carries each listing's polygon as JSON during
    the migration, but the authoritative spatial copy lives here so PostGIS can
    index, query, and serve the boundaries as GeoJSON. `listing_id` matches the
    `id` of the listing in the dataset payload.
    """

    listing_id = models.CharField(max_length=120, unique=True)
    title = models.CharField(max_length=200, blank=True)
    # WGS84 lat/lng polygons, matching the frontend map and GeoJSON output.
    geom = gis_models.PolygonField(srid=4326)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "lot geometry"
        verbose_name_plural = "lot geometries"
        ordering = ("listing_id",)

    def __str__(self):
        return f"Lot {self.listing_id}"


class RouteGeometry(gis_models.Model):
    """Normalized PostGIS line for a saved property-to-destination route.

    The dataset blob keeps the lightweight route link (``propertyId`` and
    ``destinationId``); the heavier line geometry is built in the background by
    a Celery task and stored here, so a dataset write never blocks on it. The
    line is served to the map as GeoJSON.
    """

    property_id = models.CharField(max_length=120)
    destination_id = models.CharField(max_length=120)
    title = models.CharField(max_length=200, blank=True)
    # WGS84 lat/lng line, matching the frontend map and GeoJSON output.
    geom = gis_models.LineStringField(srid=4326)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "route geometry"
        verbose_name_plural = "route geometries"
        ordering = ("property_id", "destination_id")
        constraints = [
            models.UniqueConstraint(
                fields=("property_id", "destination_id"),
                name="unique_route_property_destination",
            )
        ]

    def __str__(self):
        return f"Route {self.property_id} -> {self.destination_id}"


class NearbyPlace(gis_models.Model):
    """A neighbourhood amenity near a listing, discovered from OpenStreetMap.

    The frontend used to query the Overpass API live on every lot view, which
    was slow. Instead a Celery task fetches the nearby places once per listing
    and stores them here, so the map reads them instantly from the backend. Rows
    are keyed by ``(property_id, external_id)`` so repeated syncs upsert in place.
    """

    CATEGORY_CHOICES = (
        ("school", "School"),
        ("transport", "Transit"),
        ("dining", "Dining"),
        ("cafe", "Cafe"),
        ("groceries", "Groceries"),
        ("health", "Health"),
        ("finance", "Finance"),
    )

    property_id = models.CharField(max_length=120, db_index=True)
    # Stable id from the source, e.g. "osm-12345"; unique per property.
    external_id = models.CharField(max_length=120)
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    subtype = models.CharField(max_length=80, blank=True)
    # WGS84 point, matching the frontend map coordinates.
    point = gis_models.PointField(srid=4326)
    # Straight-line distance from the listing, in metres, stored for ordering.
    distance_m = models.PositiveIntegerField(default=0)
    source = models.CharField(max_length=20, default="osm")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "nearby place"
        verbose_name_plural = "nearby places"
        ordering = ("property_id", "distance_m")
        constraints = [
            models.UniqueConstraint(
                fields=("property_id", "external_id"),
                name="unique_nearby_property_external",
            )
        ]

    def __str__(self):
        return f"{self.name} near {self.property_id}"


class NearbyFetch(gis_models.Model):
    """Durable state for one listing's 1.5 km OpenStreetMap cache build."""

    STATUS_CHOICES = (
        ("pending", "Pending"),
        ("ready", "Ready"),
        ("empty", "Empty"),
        ("failed", "Failed"),
    )

    property_id = models.CharField(max_length=120, unique=True)
    center = gis_models.PointField(srid=4326)
    radius_m = models.PositiveIntegerField(default=1500)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    attempts = models.PositiveIntegerField(default=0)
    retry_after = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "nearby fetch"
        verbose_name_plural = "nearby fetches"
        ordering = ("property_id",)

    def __str__(self):
        return f"Nearby fetch {self.property_id}: {self.status}"
