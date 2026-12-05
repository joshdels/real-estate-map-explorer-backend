# Frontend integration guide

How the **Smart Property Solutions** Next.js app (`../real-estate-map-explorer`)
talks to this backend. The backend is the single source of truth — there is no
Supabase. This guide covers environment, the cookie-auth flow, CORS/CSRF, and
every endpoint the frontend consumes, with request/response shapes and example
`fetch` calls.

See also: [API reference](API.md) · [Installation](INSTALLATION.md) ·
[Configuration](CONFIGURATION.md) · [Architecture](ARCHITECTURE.md).

## 1. Environment

Run the backend on port `8000` and the frontend on port `3000`. In the frontend's
local environment:

```dotenv
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

Pick **one** host spelling and use it consistently. `localhost:3000` and
`127.0.0.1:3000` are different origins to the browser; the backend allows
`http://localhost:3000` by default. If you open the app on `127.0.0.1:3000`, add
that exact origin to both `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` on the
backend (see [Configuration](CONFIGURATION.md)).

## 2. Authentication (cookie JWT)

Auth is **JWT in HTTP-only cookies** — the frontend never sees or stores a raw
token, so there is nothing to put in `localStorage` and nothing to attach to an
`Authorization` header. The browser carries the session automatically **as long
as every request opts into credentials**:

```ts
// Always send cookies, both ways.
fetch(`${API}/api/v1/dataset`, { credentials: "include" });
```

| Cookie | Lifetime | Purpose |
| --- | --- | --- |
| `open_lot_access` | 60 min | Access token. |
| `open_lot_refresh` | 7 days | Refresh token (rotated on use). |

### Login / logout / current user

| Action | Call |
| --- | --- |
| Log in | `POST /api/v1/auth/login/` with `{ email, password }` |
| Log out | `POST /api/v1/auth/logout/` |
| Current user | `GET /api/v1/auth/user/` |
| Refresh token | `POST /api/v1/auth/token/refresh/` |
| Register | `POST /api/v1/auth/registration/` |

`GET /api/v1/auth/user/` returns the shape the UI needs to decide what a user may
edit:

```json
{
  "pk": 3,
  "email": "provider@example.test",
  "first_name": "",
  "last_name": "",
  "role": "client",
  "provider_id": "provider-coastal"
}
```

`role` is `administrator` | `employee` | `client`; `provider_id` is set only for
clients. Both are **read-only** — the frontend displays them but cannot change
them.

### CSRF for writes

Because auth rides on cookies, unsafe methods (`PUT`, `POST`) are CSRF-protected.
Django sets a `csrftoken` cookie; echo it back in the `X-CSRFToken` header on
writes:

```ts
function csrfToken() {
  return document.cookie.match(/csrftoken=([^;]+)/)?.[1] ?? "";
}

await fetch(`${API}/api/v1/dataset`, {
  method: "PUT",
  credentials: "include",
  headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
  body: JSON.stringify(dataset),
});
```

A `401` means the session expired — try the refresh endpoint, then retry. A `403`
on a write usually means a missing/stale `X-CSRFToken` **or** a permission denial
(see §3).

## 3. The dataset contract (Stage 1 blob)

During the migration the whole app state is one validated JSON document.

### Read (public)

```ts
const dataset = await fetch(`${API}/api/v1/dataset`, {
  credentials: "include",
}).then((r) => r.json());
```

Shape:

```json
{
  "properties": [],
  "providers": [],
  "groups": [],
  "reviews": [],
  "metadata": {},
  "utilities": {},
  "agent": {}
}
```

`properties`, `providers`, `groups`, `reviews` are always present. `metadata`,
`utilities`, `agent` and any other top-level keys are preserved as-is. Each
listing carries at least: `id`, `title`, `address`, `coordinates` (`[lat, lng]`),
`polygon` (≥ 3 `[lat, lng]` points), `area`, `price`, `status`, `utilities`.

### Write (`PUT`) and who may change what

`PUT /api/v1/dataset` replaces the document and must be sent authenticated with
the CSRF header. The backend enforces, **before saving**:

| Role | May replace |
| --- | --- |
| `administrator`, `employee` | The entire document. |
| `client` | Only `properties` and `groups` with their own `providerId`, plus the one `providers` record whose `id` equals their `provider_id`. |

For a client, every other record — other providers, reviews, shared settings —
must be sent back **byte-for-byte unchanged**. The safest pattern is
read-modify-write: fetch the current document, mutate only your records, and
`PUT` the whole thing back. A disallowed change returns `400` with a field error
naming the collection (`properties`, `groups`, or `providers`).

> **Coordinates are `[latitude, longitude]`** everywhere in the blob and on the
> map. The backend converts to/from PostGIS `(lng, lat)` internally — the
> frontend never has to.

## 4. Map geometry (GeoJSON)

Saved boundaries and routes are mirrored into PostGIS and served as GeoJSON, so
the map can load them as native layers instead of parsing the blob:

| Endpoint | Returns |
| --- | --- |
| `GET /api/v1/lots.geojson` | FeatureCollection of lot boundary polygons (`listing_id`, `title`). |
| `GET /api/v1/routes.geojson` | FeatureCollection of route lines (`property_id`, `destination_id`, `title`). |

Both are public, served as `application/geo+json`, and drop straight into
MapLibre/Leaflet as a source. Route lines are built **in the background** after a
dataset `PUT`, so immediately after a save a new route may not appear for a moment
— poll `routes.geojson` or refetch shortly after.

```ts
map.addSource("lots", {
  type: "geojson",
  data: `${API}/api/v1/lots.geojson`,
});
```

## 5. Nearby places

The map no longer calls OpenStreetMap live. Fetch a listing's cached amenities:

```ts
const res = await fetch(
  `${API}/api/v1/properties/${propertyId}/nearby`,
).then((r) => r.json());
```

```json
{
  "places": [
    {
      "id": "osm-123",
      "name": "Corner Cafe",
      "category": "cafe",
      "subtype": "Cafe",
      "coordinates": [10.001, 122.001],
      "distanceM": 180
    }
  ],
  "source": "osm"
}
```

Categories: `school`, `transport`, `dining`, `cafe`, `groceries`, `health`,
`finance`. Coordinates are `[lat, lng]`; `distanceM` is metres from the listing.

Handle the `source` field:

| `source` | Meaning | Frontend action |
| --- | --- | --- |
| `osm` | Places are stored and returned. | Render them. |
| `pending` | None stored yet; a background fetch was just enqueued. | Show a spinner and retry in a few seconds. |
| `empty` | The listing has no coordinates. | Show "no data". |

A simple poll until ready:

```ts
async function loadNearby(id: string, tries = 5): Promise<Place[]> {
  for (let i = 0; i < tries; i++) {
    const res = await fetch(`${API}/api/v1/properties/${id}/nearby`).then((r) => r.json());
    if (res.source !== "pending") return res.places;
    await new Promise((r) => setTimeout(r, 1500));
  }
  return [];
}
```

## 6. Image uploads

Uploading a property image requires an authenticated session:

```ts
const form = new FormData();
form.append("image", file);

const { url } = await fetch(`${API}/api/v1/media/images`, {
  method: "POST",
  credentials: "include",
  headers: { "X-CSRFToken": csrfToken() }, // no Content-Type: the browser sets the boundary
  body: form,
}).then((r) => r.json());
```

Store the returned `url` on the listing and `PUT` the dataset. In development the
URL points at `/media/...` on the backend; in production it points at the
configured S3-compatible bucket.

## 7. Interactive API docs

With the server running: Swagger at `/api/docs/`, ReDoc at `/api/redoc/`, and the
raw OpenAPI schema at `/api/schema/` — useful for generating a typed client.

## 8. Local test identities

After `make seed-local`, log in with password `LocalDemo123!`:

| Email | Role | Can edit |
| --- | --- | --- |
| `admin@example.test` | administrator | everything |
| `staff@example.test` | employee | everything |
| `provider@example.test` | client | only `provider-coastal` records |

Use the client account to exercise the provider write rule end-to-end. These
credentials are development fixtures only.

## Integration checklist

Run both servers (`make run` here, `npm run dev` in the frontend) and confirm:

- [ ] `GET /api/v1/dataset` loads and the map renders listings.
- [ ] Login sets the cookies and `GET /api/v1/auth/user/` returns the role.
- [ ] A staff account can `PUT` the whole dataset.
- [ ] A client account can edit only its own provider's records; a foreign edit is
      rejected with `400`.
- [ ] `lots.geojson` and `routes.geojson` load as map layers.
- [ ] Nearby places resolve from `pending` to `osm` on retry.
- [ ] An authenticated image upload returns a URL the map can display.
