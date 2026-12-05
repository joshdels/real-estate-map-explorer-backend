from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from . import nearby
from .geometry import polygon_from_points, sync_lot_geometries, sync_route_geometries
from .models import AppDataset, LotGeometry, NearbyFetch, NearbyPlace, RouteGeometry

VALID_DATASET = {"properties": [], "providers": [], "groups": [], "reviews": []}

# A small square boundary as frontend [lat, lng] points.
SQUARE = [[10.0, 122.0], [10.0, 122.001], [10.001, 122.001], [10.001, 122.0]]


def listing_with_polygon(listing_id, polygon):
    return {
        "id": listing_id,
        "title": f"Lot {listing_id}",
        "address": "Sample Road",
        "coordinates": [polygon[0][0], polygon[0][1]],
        "polygon": polygon,
        "area": "600 sqm",
        "price": 1600000,
        "status": "Available",
        "utilities": [],
    }


class DatasetApiTests(APITestCase):
    def setUp(self):
        self.url = reverse("datasets:dataset")
        self.dataset = AppDataset.objects.create(payload=VALID_DATASET)

    def test_dataset_is_public(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), VALID_DATASET)

    def test_dataset_allows_the_local_frontend_origin(self):
        response = self.client.get(self.url, HTTP_ORIGIN="http://localhost:3000")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Access-Control-Allow-Origin"], "http://localhost:3000")
        self.assertEqual(response["Access-Control-Allow-Credentials"], "true")

    def test_client_without_provider_cannot_replace_dataset(self):
        user = get_user_model().objects.create_user("client@example.test", "password")
        self.client.force_authenticate(user)
        response = self.client.put(self.url, VALID_DATASET, format="json")
        self.assertEqual(response.status_code, 400)

    def test_client_can_update_assigned_provider(self):
        self.dataset.payload = {
            **VALID_DATASET,
            "providers": [
                {"id": "mine", "name": "Before"},
                {"id": "other", "name": "Other"},
            ],
        }
        self.dataset.save()
        user = get_user_model().objects.create_user(
            "client@example.test", "password", provider_id="mine"
        )
        self.client.force_authenticate(user)
        replacement = {
            **self.dataset.payload,
            "providers": [
                {"id": "mine", "name": "After"},
                {"id": "other", "name": "Other"},
            ],
        }

        response = self.client.put(self.url, replacement, format="json")

        self.assertEqual(response.status_code, 200)
        self.dataset.refresh_from_db()
        self.assertEqual(self.dataset.payload["providers"][0]["name"], "After")

    def test_client_cannot_update_another_provider(self):
        self.dataset.payload = {
            **VALID_DATASET,
            "providers": [
                {"id": "mine", "name": "Mine"},
                {"id": "other", "name": "Other"},
            ],
        }
        self.dataset.save()
        user = get_user_model().objects.create_user(
            "client@example.test", "password", provider_id="mine"
        )
        self.client.force_authenticate(user)
        replacement = {
            **self.dataset.payload,
            "providers": [
                {"id": "mine", "name": "Mine"},
                {"id": "other", "name": "Changed"},
            ],
        }

        response = self.client.put(self.url, replacement, format="json")

        self.assertEqual(response.status_code, 400)
        self.dataset.refresh_from_db()
        self.assertEqual(self.dataset.payload["providers"][1]["name"], "Other")

    def test_employee_can_replace_valid_dataset(self):
        user = get_user_model().objects.create_user(
            "staff@example.test", "password", role="employee"
        )
        self.client.force_authenticate(user)
        replacement = {**VALID_DATASET, "metadata": {"version": 1}}
        response = self.client.put(self.url, replacement, format="json")
        self.assertEqual(response.status_code, 200)
        self.dataset.refresh_from_db()
        self.assertEqual(self.dataset.payload, replacement)

    def test_invalid_dataset_is_rejected(self):
        user = get_user_model().objects.create_user(
            "staff@example.test", "password", role="employee"
        )
        self.client.force_authenticate(user)
        response = self.client.put(self.url, {"properties": []}, format="json")
        self.assertEqual(response.status_code, 400)


class ApiDocumentationTests(APITestCase):
    def test_openapi_schema_is_public_and_describes_dataset_methods(self):
        response = self.client.get(reverse("api-schema"), HTTP_ACCEPT="application/json")

        self.assertEqual(response.status_code, 200)
        schema = response.json()
        dataset_path = schema["paths"][reverse("datasets:dataset")]
        self.assertEqual(set(dataset_path), {"get", "put"})
        self.assertEqual(dataset_path["get"].get("security", []), [])

    def test_swagger_ui_is_public(self):
        response = self.client.get(reverse("api-docs"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("api-schema"))

    def test_redoc_ui_is_public(self):
        response = self.client.get(reverse("api-redoc"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("api-schema"))


class LotGeometryTests(APITestCase):
    def setUp(self):
        self.url = reverse("datasets:dataset")
        self.geojson_url = reverse("datasets:lots-geojson")
        self.dataset = AppDataset.objects.create(payload=VALID_DATASET)

    def test_polygon_from_points_converts_lat_lng_to_lng_lat(self):
        polygon = polygon_from_points(SQUARE)
        self.assertIsNotNone(polygon)
        self.assertEqual(polygon.srid, 4326)
        # First point [lat=10.0, lng=122.0] becomes (x=lng, y=lat).
        self.assertAlmostEqual(polygon.coords[0][0][0], 122.0)
        self.assertAlmostEqual(polygon.coords[0][0][1], 10.0)

    def test_polygon_from_points_rejects_degenerate_rings(self):
        self.assertIsNone(polygon_from_points([[10.0, 122.0], [10.0, 122.0]]))
        self.assertIsNone(polygon_from_points("not points"))

    def test_sync_upserts_and_prunes_geometries(self):
        sync_lot_geometries({"properties": [listing_with_polygon("lot-a", SQUARE)]})
        self.assertEqual(LotGeometry.objects.count(), 1)
        self.assertTrue(LotGeometry.objects.filter(listing_id="lot-a").exists())

        # Removing the listing from a later save prunes its geometry.
        sync_lot_geometries({"properties": []})
        self.assertEqual(LotGeometry.objects.count(), 0)

    def test_staff_put_persists_edited_points_to_postgis(self):
        user = get_user_model().objects.create_user(
            "staff@example.test", "password", role="employee"
        )
        self.client.force_authenticate(user)
        payload = {**VALID_DATASET, "properties": [listing_with_polygon("lot-a", SQUARE)]}
        response = self.client.put(self.url, payload, format="json")
        self.assertEqual(response.status_code, 200)
        lot = LotGeometry.objects.get(listing_id="lot-a")
        self.assertEqual(lot.geom.srid, 4326)

    def test_geojson_endpoint_is_public_feature_collection(self):
        sync_lot_geometries({"properties": [listing_with_polygon("lot-a", SQUARE)]})
        response = self.client.get(self.geojson_url)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["type"], "FeatureCollection")
        self.assertEqual(len(body["features"]), 1)
        self.assertEqual(body["features"][0]["geometry"]["type"], "Polygon")


def dataset_with_route():
    return {
        **VALID_DATASET,
        "properties": [listing_with_polygon("lot-a", SQUARE)],
        "destinations": [
            {
                "id": "dest-1",
                "name": "Town hall",
                "type": "landmark",
                "coordinates": [10.02, 122.02],
            }
        ],
        "routes": [{"id": "route-1", "propertyId": "lot-a", "destinationId": "dest-1"}],
    }


class RouteGeometryTests(APITestCase):
    def setUp(self):
        self.url = reverse("datasets:dataset")
        self.geojson_url = reverse("datasets:routes-geojson")
        self.dataset = AppDataset.objects.create(payload=VALID_DATASET)

    def test_sync_builds_line_from_listing_to_destination(self):
        summary = sync_route_geometries(dataset_with_route())
        self.assertEqual(summary["written"], 1)
        route = RouteGeometry.objects.get(property_id="lot-a", destination_id="dest-1")
        self.assertEqual(route.geom.srid, 4326)
        self.assertEqual(route.geom.geom_type, "LineString")
        # Line runs (lng, lat) from the listing point to the destination point.
        self.assertAlmostEqual(route.geom.coords[0][0], 122.0)
        self.assertAlmostEqual(route.geom.coords[-1][0], 122.02)

    def test_sync_skips_routes_with_missing_endpoints_and_prunes(self):
        sync_route_geometries(dataset_with_route())
        self.assertEqual(RouteGeometry.objects.count(), 1)
        # A later save without the destination drops the route line.
        sync_route_geometries(
            {**VALID_DATASET, "routes": [{"propertyId": "lot-a", "destinationId": "gone"}]}
        )
        self.assertEqual(RouteGeometry.objects.count(), 0)

    def test_staff_put_builds_route_inline_and_persists(self):
        user = get_user_model().objects.create_user(
            "staff@example.test", "password", role="employee"
        )
        self.client.force_authenticate(user)
        response = self.client.put(self.url, dataset_with_route(), format="json")
        self.assertEqual(response.status_code, 200)
        # Route geometry is rebuilt synchronously on the write path.
        self.assertTrue(RouteGeometry.objects.filter(property_id="lot-a").exists())

    def test_geojson_endpoint_is_public_feature_collection(self):
        sync_route_geometries(dataset_with_route())
        response = self.client.get(self.geojson_url)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["type"], "FeatureCollection")
        self.assertEqual(len(body["features"]), 1)
        self.assertEqual(body["features"][0]["geometry"]["type"], "LineString")


# Two raw OSM nodes as the Overpass API would return them.
OVERPASS_ELEMENTS = [
    {"id": 1, "lat": 10.001, "lon": 122.001, "tags": {"amenity": "cafe", "name": "Corner Cafe"}},
    {"id": 2, "lat": 10.002, "lon": 122.002, "tags": {"shop": "supermarket", "name": "Sam Mart"}},
]


def dataset_with_listing():
    return {**VALID_DATASET, "properties": [listing_with_polygon("lot-a", SQUARE)]}


class NearbyPlacesTests(APITestCase):
    def setUp(self):
        self.dataset_url = reverse("datasets:dataset")
        self.nearby_url = reverse("datasets:property-nearby", args=["lot-a"])
        self.dataset = AppDataset.objects.create(payload=dataset_with_listing())

    def test_classify_maps_known_tags(self):
        self.assertEqual(nearby.classify({"amenity": "cafe"}), ("cafe", "Cafe"))
        self.assertEqual(nearby.classify({"shop": "supermarket"})[0], "groceries")
        self.assertIsNone(nearby.classify({"amenity": "fountain"}))

    @patch.object(nearby, "fetch_overpass_elements", return_value=OVERPASS_ELEMENTS)
    def test_sync_stores_places_for_a_listing(self, _mock):
        written = nearby.sync_property_nearby("lot-a", [10.0, 122.0])
        self.assertEqual(written, 2)
        place = NearbyPlace.objects.get(external_id="osm-1")
        self.assertEqual(place.category, "cafe")
        self.assertEqual(place.point.srid, 4326)
        # Stored as (lng, lat); served back to the map as [lat, lng].
        self.assertAlmostEqual(place.point.x, 122.001)
        self.assertEqual(NearbyFetch.objects.get(property_id="lot-a").status, "ready")

    @patch.object(nearby, "fetch_overpass_elements", return_value=None)
    def test_failed_lookup_keeps_existing_rows(self, _mock):
        NearbyPlace.objects.create(
            property_id="lot-a",
            external_id="osm-9",
            name="Kept",
            category="cafe",
            point="POINT(122 10)",
        )
        self.assertEqual(nearby.sync_property_nearby("lot-a", [10.0, 122.0]), 0)
        self.assertTrue(NearbyPlace.objects.filter(external_id="osm-9").exists())
        self.assertEqual(NearbyFetch.objects.get(property_id="lot-a").status, "failed")

    @patch.object(nearby, "fetch_overpass_elements", return_value=OVERPASS_ELEMENTS)
    def test_sync_missing_only_fills_listings_without_places(self, mock_fetch):
        nearby.sync_missing_nearby(self.dataset.payload)
        self.assertEqual(mock_fetch.call_count, 1)
        # A second run skips the already-populated listing.
        nearby.sync_missing_nearby(self.dataset.payload)
        self.assertEqual(mock_fetch.call_count, 1)

    @patch.object(nearby, "fetch_overpass_elements", return_value=OVERPASS_ELEMENTS)
    def test_endpoint_fetches_inline_then_serves_from_db(self, mock_fetch):
        # The first read fetches from Overpass inline and returns the places; a
        # repeated read is served from the database without fetching again.
        response = self.client.get(self.nearby_url)
        repeated = self.client.get(self.nearby_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "osm")
        self.assertTrue(response.json()["places"])
        self.assertEqual(repeated.json()["source"], "osm")
        mock_fetch.assert_called_once()
        self.assertTrue(NearbyPlace.objects.filter(property_id="lot-a").exists())

    @patch.object(nearby, "fetch_overpass_elements", return_value=[])
    def test_empty_result_is_persisted_and_does_not_loop(self, _mock):
        first = self.client.get(self.nearby_url)
        second = self.client.get(self.nearby_url)

        self.assertEqual(first.json()["source"], "empty")
        self.assertEqual(second.json()["source"], "empty")
        self.assertEqual(NearbyFetch.objects.get(property_id="lot-a").attempts, 1)

    @patch.object(nearby, "fetch_overpass_elements", return_value=OVERPASS_ELEMENTS)
    def test_explicit_refresh_retries_an_empty_cache(self, mock_fetch):
        NearbyFetch.objects.create(
            property_id="lot-a",
            center="POINT(122 10)",
            status="empty",
        )

        response = self.client.get(f"{self.nearby_url}?refresh=1")

        self.assertEqual(response.json()["source"], "osm")
        self.assertEqual(len(response.json()["places"]), 2)
        mock_fetch.assert_called_once()

    def test_endpoint_reports_empty_for_unknown_listing(self):
        response = self.client.get(
            reverse("datasets:property-nearby", args=["not-a-listing"])
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "empty")

    @patch.object(nearby, "fetch_overpass_elements", return_value=OVERPASS_ELEMENTS)
    def test_endpoint_serves_stored_places(self, _mock):
        nearby.sync_property_nearby("lot-a", [10.0, 122.0])
        response = self.client.get(self.nearby_url)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["source"], "osm")
        self.assertEqual(len(body["places"]), 2)
        first = body["places"][0]
        self.assertIn("category", first)
        self.assertEqual(len(first["coordinates"]), 2)
