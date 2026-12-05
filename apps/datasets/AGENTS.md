# apps/datasets — dataset blob, PostGIS geometry, nearby places

The heart of the backend. Owns the temporary whole-dataset API, the normalized
PostGIS geometry derived from it, the OpenStreetMap "nearby places" cache, and the
Celery tasks that build both in the background. Read the root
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
| `tasks.py` | Celery tasks: `build_route_geometries`, `build_nearby_places`, `build_nearby_for_property`. |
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
3. `build_route_geometries.delay(...)` and `build_nearby_places.delay(...)` run
   **in the background** so the write returns immediately and never blocks on
   route math or the external Overpass call.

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
  enqueues `build_nearby_for_property` and returns `source: "pending"` (the client
  retries), or `source: "empty"` when the listing has no coordinates.
- In eager mode (local/tests, `CELERY_TASK_ALWAYS_EAGER`) the task runs inline, so
  the view returns the freshly stored places instead of making the client poll.
- `make backfill-nearby` warms every listing; `manage.py backfill_nearby --force`
  refreshes listings that already have data.

## Celery

Tasks are defined here and registered via the app in `config/celery.py`. The
broker defaults to local Redis (`CELERY_BROKER_URL`). Run a worker with
`celery -A config worker -l info`. Local settings and tests set
`CELERY_TASK_ALWAYS_EAGER=true`, so no broker or worker is needed to develop.

## Tests

`tests.py` is the largest suite in the project. Cover, at minimum, any change to:
blob validation, the client-replacement permission, geometry conversion, the
nearby classifier/storage, and the GeoJSON output. Run `make test`.
