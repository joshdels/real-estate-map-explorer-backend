# Architecture

How the backend is laid out and why. For setup see [Installation](INSTALLATION.md),
for endpoints see the [API reference](API.md), and for consuming it see the
[Frontend integration guide](FRONTEND.md).

## System shape

```
Next.js frontend (:3000)                Django backend (:8000)
  real-estate-map-explorer   ── HTTP ──▶   DRF /api/v1/
                             cookies         │
                                             ├── apps.accounts     auth, users, roles
                                             ├── apps.datasets      blob + PostGIS + nearby
                                             └── apps.media_uploads image uploads
                                             │
                             ┌───────────────┴────────────────┐
                        PostgreSQL                        Object storage
                        + PostGIS                          (local / S3)
                                             │
                                             └── Overpass API (OpenStreetMap)
```

The backend is the **single source of truth**. There is no Supabase; all data
lives in PostgreSQL + PostGIS and is served through DRF.

## Project layout

| Path | Contents | Guide |
| --- | --- | --- |
| `config/` | Django settings, URL root. No business logic. | [config/AGENTS.md](../config/AGENTS.md) |
| `apps/accounts/` | Custom user model, roles, provider assignment, auth endpoints. | [apps/accounts/AGENTS.md](../apps/accounts/AGENTS.md) |
| `apps/datasets/` | Blob dataset API, PostGIS geometry, nearby places, derived-data builders. | [apps/datasets/AGENTS.md](../apps/datasets/AGENTS.md) |
| `apps/media_uploads/` | Authenticated property image uploads. | [apps/media_uploads/AGENTS.md](../apps/media_uploads/AGENTS.md) |
| `core/` | Shared templates and resources. **Not** a Django app. | [core/AGENTS.md](../core/AGENTS.md) |
| `static/` | Shared frontend assets served by Django. | — |
| `docs/` | This documentation set. | — |

Each folder carries an `AGENTS.md` describing its invariants; the root
[AGENTS.md](../AGENTS.md) is the entry point. Read the folder's guide before
changing code in it.

## Request → data flow

### Reads
`GET` endpoints are public. The blob (`/api/v1/dataset`) and the derived GeoJSON
layers (`lots.geojson`, `routes.geojson`) and nearby places are all read without
authentication, because the map is public.

### Writes
A `PUT /api/v1/dataset` is the one heavy write:

1. **Authorize** — `CanReplaceDataset` requires a signed-in staff or client user.
2. **Validate** — the serializer enforces required listing fields, coordinates,
   and polygon size.
3. **Scope (clients)** — `validate_client_replacement` rejects any change outside
   the caller's own provider records.
4. **Persist** — the blob is saved; `sync_lot_geometries` mirrors boundaries into
   PostGIS **synchronously**.
5. **Rebuild** — route lines and nearby places are rebuilt **synchronously** in
   the same request, so a save never leaves derived data stale.

## The two data layers

During the migration there are two layers, and the direction of truth matters:

- **Source of truth:** the `AppDataset` JSON blob. Everything the frontend edits
  lives here.
- **Derived caches:** `LotGeometry`, `RouteGeometry`, and `NearbyPlace` are
  rebuilt *from* the blob (or from OpenStreetMap) for fast spatial queries and
  GeoJSON output. They are never edited directly and a failed rebuild must leave
  existing rows intact.

The blob endpoint stays until the normalized-table migration is complete; see the
[Migration plan](MIGRATION.md).

## Coordinate convention

One rule, applied at the boundary and nowhere else:

- Frontend, dataset blob, and API JSON: **`[latitude, longitude]`**.
- PostGIS and GeoJSON: **`(longitude, latitude)`**, SRID 4326 (WGS84).

Conversion happens only in `apps/datasets/geometry.py` and
`apps/datasets/nearby.py`.

## Authentication

Cookie-based JWT via `dj-rest-auth` + `django-allauth`. Access/refresh tokens live
in HTTP-only cookies (`open_lot_access`, `open_lot_refresh`); the access token is
deliberately 60 minutes so long-lived map sessions do not silently fail writes.
Google/Facebook login is implemented but parked behind `ENABLE_SOCIAL_AUTH`.

## Derived-data processing

Route-geometry and nearby-place building run **synchronously** on the dataset
write path (`apps/datasets/tasks.py`, called from `DatasetView.put`). At current
scale (low traffic, little geoprocessing) this is cheap enough to run inline, so
there is no broker or background worker to operate. If write latency ever becomes
a problem, those builders are the units of work to move back onto a queue.

## Storage

Uploaded images use `default_storage`: local `MEDIA_ROOT` in development, and an
a Backblaze B2 bucket in production when `B2_BUCKET_NAME` is set.

## External dependencies

- **PostgreSQL + PostGIS** — spatial database (required for geometry endpoints).
- **OpenStreetMap Overpass API** — queried server-side for nearby amenities; only
  a listing's coordinates are ever sent.
- **Object storage** — optional S3-compatible bucket for media in production.
