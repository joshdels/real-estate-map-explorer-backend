# apps/datasets — dataset blob, PostGIS geometry, nearby places

The heart of the backend. Owns the temporary whole-dataset API, the normalized
PostGIS geometry derived from it, the OpenStreetMap "nearby places" cache, and the
synchronous builders that rebuild both on the write path. Read the root
[AGENTS.md](../../AGENTS.md) and [apps/AGENTS.md](../AGENTS.md) first.

## Layout

| File | Role |
| --- | --- |
| `models.py` | `AppDataset` (the JSON blob), `LotGeometry`, `RouteGeometry`, `NearbyPlace`. |
| `serializers.py` | Blob validation + `validate_client_replacement` (the provider write rule). |
| `permissions.py` | `CanReplaceDataset` — staff or any signed-in client may `PUT`. |
| `views.py` | `DatasetView` (GET/PUT), `LotGeometryGeoJSONView`, `RouteGeometryGeoJSONView`, `PropertyNearbyView`. |
| `geometry.py` | Blob polygons/routes → PostGIS `LotGeometry` / `RouteGeometry`. Coordinate conversion lives here. |
| `nearby.py` | Overpass fetch + classify + store into `NearbyPlace`. Mirrors the old frontend `src/lib/nearby.ts`. |
| `tasks.py` | Synchronous builders: `build_route_geometries`, `build_nearby_places`, `build_nearby_for_property`. |
| `management/commands/` | `seed_dataset` (load the demo blob), `backfill_nearby` (warm/refresh all listings). |
| `urls.py` | `dataset`, `lots.geojson`, `routes.geojson`, `properties/<id>/nearby`. |

## Endpoints

| Method + path | Auth | Purpose |
| --- | --- | --- |
| `GET /api/v1/dataset` | public | The whole validated blob document. |
| `PUT /api/v1/dataset` | staff / owning client | Replace the blob (with the provider rule). |
| `GET /api/v1/lots.geojson` | public | All lot boundaries from PostGIS as GeoJSON. |
| `GET /api/v1/routes.geojson` | public | All background-built route lines as GeoJSON. |
| `GET /api/v1/properties/<id>/nearby` | public | Stored amenities; enqueues a fetch if none yet. |

## The two-layer data model (read before changing anything)

The blob is the **source of truth** during the migration. PostGIS geometry and
nearby places are **derived caches** rebuilt from the blob — never the other way
round.

1. A `PUT /api/v1/dataset` validates and saves the blob (`AppDataset.payload`).
2. In the same request, `sync_lot_geometries` mirrors every listing polygon into
   `LotGeometry` **synchronously** (so a save never leaves boundaries stale).
3. In the same request, `build_route_geometries(...)` and `build_nearby_places(...)`
   rebuild the route lines and warm nearby places **synchronously**. At current
   scale this is cheap enough to run on the write path, so there is no broker or
   worker. A dataset `PUT` that adds listings does block on the Overpass fetch for
   those listings — acceptable while traffic and geoprocessing stay low.

Because geometry and nearby data are derived, a failed or empty rebuild must leave
existing rows intact rather than wipe them (see `sync_property_nearby`).

## Invariants — do not break these

- **Keep the blob endpoint** until the normalized-table migration is complete.
  The frontend's migration plan depends on it
  (`../real-estate-map-explorer/docs/MIGRATION_DJANGO_DRF.md`).
- **Enforce the provider write rule in DRF, before saving.** A `client` may change
  only `properties`, `groups`, and the one `providers` record matching
  `request.user.provider_id`. Everything else — other providers' records, reviews,
  shared settings — must stay byte-for-byte identical. This is
  `validate_client_replacement` and it runs in `DatasetView.put` for clients.
  Staff (`administrator`, `employee`) may replace the whole blob.
- **Coordinate order:** the blob and the frontend use `[latitude, longitude]`;
  PostGIS and GeoJSON use `(longitude, latitude)` at SRID 4326. Convert only in
  `geometry.py` / `nearby.py`, never scatter conversions through views or models.
- **Only coordinates go to OpenStreetMap.** `nearby.py` sends a listing's lat/lng
  to Overpass and nothing else. Do not send listing names, prices, or user data.
- Required listing fields are enforced in `serializers.py`
  (`REQUIRED_LISTING_FIELDS`): two coordinates, and a polygon of at least three
  points. Keep validation there, not in the view.

## Nearby places flow

- `GET …/nearby` returns stored rows with `source: "osm"`. With none stored, it
  fetches from OpenStreetMap inline and returns the freshly stored places (or
  `source: "empty"` when the listing has no coordinates or Overpass finds
  nothing, `source: "error"` on a transient failure). The `source: "pending"`
  response remains as a fallback but is not reached on the normal path.
- `make backfill-nearby` warms every listing; `manage.py backfill_nearby --force`
  refreshes listings that already have data.

## Builders (`tasks.py`)

The three builders are plain synchronous functions, not queued tasks — the views
call them directly. If write latency ever becomes a problem, these are the units
of work to move back onto a queue (the Celery wiring is in git history).

## Tests

`tests.py` is the largest suite in the project. Cover, at minimum, any change to:
blob validation, the client-replacement permission, geometry conversion, the
nearby classifier/storage, and the GeoJSON output. Run `make test`.
