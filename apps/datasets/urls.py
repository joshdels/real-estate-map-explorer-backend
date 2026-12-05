from django.urls import path

from .views import (
    DatasetView,
    LotGeometryGeoJSONView,
    PropertyNearbyView,
    RouteGeometryGeoJSONView,
)

app_name = "datasets"
urlpatterns = [
    path("dataset", DatasetView.as_view(), name="dataset"),
    path("lots.geojson", LotGeometryGeoJSONView.as_view(), name="lots-geojson"),
    path("routes.geojson", RouteGeometryGeoJSONView.as_view(), name="routes-geojson"),
    path(
        "properties/<str:property_id>/nearby",
        PropertyNearbyView.as_view(),
        name="property-nearby",
    ),
]
