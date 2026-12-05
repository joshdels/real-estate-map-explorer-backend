import json

from django.contrib.gis.geos import Point
from django.core.serializers import serialize
from django.http import Http404, HttpResponse
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .geometry import sync_lot_geometries
from .models import AppDataset, LotGeometry, NearbyFetch, NearbyPlace, RouteGeometry
from .nearby import RADIUS_M
from .permissions import CanReplaceDataset
from .serializers import (
    DatasetPayloadSerializer,
    DatasetSerializer,
    validate_client_replacement,
)
from .tasks import build_nearby_for_property, build_nearby_places, build_route_geometries


class DatasetView(APIView):
    def get_permissions(self):
        return [AllowAny()] if self.request.method == "GET" else [CanReplaceDataset()]

    def get_object(self):
        dataset = AppDataset.objects.order_by("pk").first()
        if dataset is None:
            raise Http404("The dataset has not been seeded yet.")
        return dataset

    @extend_schema(
        operation_id="dataset_retrieve",
        summary="Get the shared dataset",
        description="Publicly returns the current validated whole-dataset JSON document.",
        responses={200: DatasetPayloadSerializer},
        auth=[],
        tags=["dataset"],
    )
    def get(self, request):
        return Response(self.get_object().payload)

    @extend_schema(
        operation_id="dataset_replace",
        summary="Replace the shared dataset",
        description=(
            "Replaces the temporary dataset blob. Staff may replace it; clients may change only "
            "records owned by their assigned provider."
        ),
        request=DatasetPayloadSerializer,
        responses={200: DatasetPayloadSerializer},
        tags=["dataset"],
    )
    def put(self, request):
        dataset = self.get_object()
        serializer = DatasetSerializer(dataset, data={"payload": request.data})
        serializer.is_valid(raise_exception=True)
        if request.user.role == "client":
            validate_client_replacement(
                dataset.payload,
                serializer.validated_data["payload"],
                request.user.provider_id,
            )
        saved = serializer.save()
        # Mirror every listing boundary into PostGIS so saved/edited plot points
        # persist as real geometry, not only inside the JSON blob.
        sync_lot_geometries(saved.payload)
        # Rebuild the derived caches inline. At current scale this is cheap enough
        # to run on the request path, so there is no broker or worker to operate.
        build_route_geometries(saved.payload)
        # Warm nearby places for any new listing so the map never has to call
        # OpenStreetMap live. Only listings without stored places are fetched.
        build_nearby_places(saved.payload)
        return Response(saved.payload)


class LotGeometryGeoJSONView(APIView):
    """Publicly serves every stored lot boundary as a GeoJSON FeatureCollection."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="lot_geometries_geojson",
        summary="Get lot boundaries as GeoJSON",
        description="Returns all stored listing boundaries from PostGIS as GeoJSON features.",
        responses={200: {"type": "object"}},
        auth=[],
        tags=["dataset"],
    )
    def get(self, request):
        collection = serialize(
            "geojson",
            LotGeometry.objects.all(),
            geometry_field="geom",
            fields=("listing_id", "title"),
        )
        return HttpResponse(
            json.dumps(json.loads(collection)),
            content_type="application/geo+json",
        )


class RouteGeometryGeoJSONView(APIView):
    """Publicly serves every background-built route line as a GeoJSON FeatureCollection."""

    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="route_geometries_geojson",
        summary="Get route lines as GeoJSON",
        description=(
            "Returns all stored property-to-destination route lines from PostGIS as "
            "GeoJSON features. Lines are built in the background after a dataset write."
        ),
        responses={200: {"type": "object"}},
        auth=[],
        tags=["dataset"],
    )
    def get(self, request):
        collection = serialize(
            "geojson",
            RouteGeometry.objects.all(),
            geometry_field="geom",
            fields=("property_id", "destination_id", "title"),
        )
        return HttpResponse(
            json.dumps(json.loads(collection)),
            content_type="application/geo+json",
        )


class PropertyNearbyView(APIView):
    """Publicly serves a listing's stored nearby places.

    The map reads neighbourhood amenities from here instead of calling
    OpenStreetMap live. The first read for a listing fetches from OpenStreetMap
    inline and returns the result; later reads are served from the database.
    The durable fetch state distinguishes ready, empty, and failed lookups so a
    transient Overpass outage does not wipe good data and successful reloads
    stay database-only.
    """

    permission_classes = [AllowAny]

    def _property_coordinates(self, property_id):
        dataset = AppDataset.objects.order_by("pk").first()
        if dataset is None or not isinstance(dataset.payload, dict):
            return None
        properties = dataset.payload.get("properties")
        if not isinstance(properties, list):
            return None
        for listing in properties:
            if isinstance(listing, dict) and listing.get("id") == property_id:
                return listing.get("coordinates")
        return None

    @extend_schema(
        operation_id="property_nearby",
        summary="Get a listing's nearby places",
        description=(
            "Returns neighbourhood amenities stored for a listing. If none are "
            "stored yet, a background fetch from OpenStreetMap is enqueued and the "
            "response reports source 'pending'."
        ),
        responses={200: {"type": "object"}},
        auth=[],
        tags=["dataset"],
    )
    @staticmethod
    def _serialize(places):
        return [
            {
                "id": place.external_id,
                "name": place.name,
                "category": place.category,
                "subtype": place.subtype,
                # Frontend map order is [lat, lng].
                "coordinates": [place.point.y, place.point.x],
                "distanceM": place.distance_m,
            }
            for place in places
        ]

    def get(self, request, property_id):
        coordinates = self._property_coordinates(property_id)
        if coordinates is None:
            return Response({"places": [], "source": "empty"})

        try:
            center = Point(float(coordinates[1]), float(coordinates[0]), srid=4326)
        except (IndexError, TypeError, ValueError):
            return Response({"places": [], "source": "empty"})

        state, created = NearbyFetch.objects.get_or_create(
            property_id=property_id,
            defaults={"center": center, "radius_m": RADIUS_M, "status": "pending"},
        )
        moved = state.center.distance(center) > 0.00001
        radius_changed = state.radius_m != RADIUS_M
        retry_due = state.status == "failed" and (
            state.retry_after is None or state.retry_after <= timezone.now()
        )
        refresh_empty = request.query_params.get("refresh") == "1"
        explicit_retry = refresh_empty and state.status in {"empty", "failed"}
        places = list(NearbyPlace.objects.filter(property_id=property_id))
        if places and state.status == "ready" and not moved and not radius_changed:
            return Response({"places": self._serialize(places), "source": "osm"})
        should_fetch = created or moved or radius_changed or retry_due or explicit_retry
        if state.status == "empty" and not moved and not radius_changed and not refresh_empty:
            return Response({"places": [], "source": "empty"})
        if state.status == "failed" and not retry_due and not refresh_empty:
            retry_ms = max(0, int((state.retry_after - timezone.now()).total_seconds() * 1000))
            return Response({"places": [], "source": "error", "retryAfterMs": retry_ms})

        # Run the bounded Overpass work inline so a first read fills the database
        # and returns the result in the same response.
        if should_fetch:
            state.center = center
            state.radius_m = RADIUS_M
            state.status = "pending"
            state.retry_after = None
            state.save()
            build_nearby_for_property(property_id, coordinates)
            places = list(NearbyPlace.objects.filter(property_id=property_id))
            if places:
                return Response({"places": self._serialize(places), "source": "osm"})
            state.refresh_from_db()
            if state.status == "empty":
                return Response({"places": [], "source": "empty"})
            if state.status == "failed":
                return Response({"places": [], "source": "error", "retryAfterMs": 300000})
        return Response({"places": [], "source": "pending", "retryAfterMs": 2500})
