import json

from django.conf import settings
from django.core.serializers import serialize
from django.http import Http404, HttpResponse
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .geometry import sync_lot_geometries
from .models import AppDataset, LotGeometry, NearbyPlace, RouteGeometry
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
        # Build route lines in the background so the write returns immediately and
        # route work never blocks or conflicts with the frontend. With a broker it
        # is queued; in development/tests it runs eagerly.
        build_route_geometries.delay(saved.payload)
        # Warm nearby places for any new listing so the map never has to call
        # OpenStreetMap live. Only listings without stored places are fetched.
        build_nearby_places.delay(saved.payload)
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
    OpenStreetMap live. The read path never fetches live, so it always returns
    fast: places are pre-built by ``backfill_nearby`` (run by ``make
    seed-local``) and filled for new listings on save. If a listing still has no
    places stored, a real worker gets a background fetch queued and the response
    reports ``source: "pending"``; in local eager mode there is no worker, so it
    simply reports pending and the pre-build is expected to have covered it.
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
        places = list(NearbyPlace.objects.filter(property_id=property_id))
        if places:
            return Response({"places": self._serialize(places), "source": "osm"})

        coordinates = self._property_coordinates(property_id)
        if coordinates is None:
            return Response({"places": [], "source": "empty"})

        # Never fetch live on the read path: a live Overpass call blocks the
        # response for seconds and is the main cause of slow first clicks. With
        # a real worker we queue a background fetch so a later request finds the
        # places stored. In eager mode (local/tests) there is no worker and an
        # inline fetch here would block, so we skip it: the pre-build
        # (``make backfill-nearby``) is responsible for covering every listing.
        if not getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
            build_nearby_for_property.delay(property_id, coordinates)
        return Response({"places": [], "source": "pending"})
