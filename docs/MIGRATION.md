# Migration plan

This backend replaces the app's former Supabase data layer. It is the single
source of truth: data lives in PostgreSQL + PostGIS and is served through a
temporary whole-dataset JSON contract while the domain is normalized into tables.

The endpoint shape follows the frontend plan at
`../real-estate-map-explorer/docs/MIGRATION_DJANGO_DRF.md`.

## Stages

1. **Serve the dataset blob.** Django serves the validated dataset blob and the
   frontend uses it through a Django repository.
   *Done — the frontend uses Django as its only data source and shows a
   "not connected" state when the backend is unreachable.*

2. **Normalize the domain.** Move listings, providers, groups, reviews, reports,
   and assisted cases into PostgreSQL tables.
   *In progress — lot and route geometry are already normalized into PostGIS
   tables (`datasets_lotgeometry`, `datasets_routegeometry`).*

3. **Switch auth and roles** to this project's endpoints.
   *Done — email login is the only path; the demo passcode was removed.*

## The blob stage contract

While stage 2 is unfinished, the whole-dataset endpoint stays available.

- `GET /api/v1/dataset` — public; returns the whole validated dataset JSON.
- `PUT /api/v1/dataset` — replaces the document.

The body and response share this shape; optional top-level keys such as
`metadata`, `utilities`, and `agent` are preserved:

```json
{
  "properties": [],
  "providers": [],
  "groups": [],
  "reviews": []
}
```

### Write permissions (enforced before saving)

- Staff (administrators and employees) may replace the entire document.
- A **client** request is accepted only when changes are limited to its assigned
  provider plus properties and groups whose `providerId` matches the account's
  `provider_id`. Shared settings, reviews, and other providers' records must stay
  byte-for-byte equivalent.

Validation lives in `apps/datasets/serializers.py` and the DRF permissions in
`apps/datasets/permissions.py`. Listings must carry their required fields, two
coordinates, and at least three polygon points.

### Geometry side effects

On every dataset save, listing polygons are mirrored into the PostGIS
`datasets_lotgeometry` table (one real `Polygon` per listing, SRID 4326). After a
write, a Celery task (`datasets.build_route_geometries`) builds the
property-to-destination route lines into `datasets_routegeometry` in the
background, so the write returns immediately. These are read back as GeoJSON:

- `GET /api/v1/lots.geojson` — all stored lot boundaries.
- `GET /api/v1/routes.geojson` — all stored route lines.

## Finishing the migration

The blob endpoint is removed only once the normalized tables fully replace it.
Until then, keep it working and keep the geometry mirroring in step with it.

## Enabling social login

Google and Facebook login ship but are parked. To enable later, set
`ENABLE_SOCIAL_AUTH=true`, which adds:

- `POST /api/v1/auth/google/`
- `POST /api/v1/auth/facebook/`

Provide OAuth credentials **either** through the environment variables in
`.env.example` **or** as `SocialApp` records in Django admin — never both for the
same provider. Register the callback URLs and allowed domains in the Google and
Meta consoles before sign-in can work.
