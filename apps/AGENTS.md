# apps/ — Django applications

Every Django application lives here. `apps/__init__.py` makes this a package; each
app is imported as `apps.<name>` and registered in `config/settings/base.py`
`INSTALLED_APPS` by its `AppConfig` (e.g. `apps.datasets.apps.DatasetsConfig`).

Read the root [AGENTS.md](../AGENTS.md) first — its stack, rules, and commands
apply everywhere. This file adds only what is specific to the app layer.

## The apps

| App | Owns | Nested guide |
| --- | --- | --- |
| `accounts` | Custom user model, roles, provider assignment, auth endpoints. | [accounts/AGENTS.md](accounts/AGENTS.md) |
| `datasets` | Blob dataset contract, PostGIS geometry, nearby places, derived-data builders. | [datasets/AGENTS.md](datasets/AGENTS.md) |
| `media_uploads` | Authenticated property image uploads to local or S3 storage. | [media_uploads/AGENTS.md](media_uploads/AGENTS.md) |

## Conventions for every app

- Keep views thin: push validation into serializers and models, authorization into
  DRF permission classes. A view should read, validate, delegate, and respond.
- URLs are versioned under `/api/v1/` (wired in [config/urls.py](../config/urls.py))
  and every pattern has a `name`; reference them with `reverse()` / named lookups,
  never hardcoded paths.
- Annotate public DRF views with `drf_spectacular`'s `@extend_schema` so the
  OpenAPI schema at `/api/schema/` stays accurate. Public endpoints pass `auth=[]`.
- Spatial fields are WGS84 (SRID 4326). The frontend and dataset blob use
  `[latitude, longitude]`; PostGIS and GeoJSON use `(longitude, latitude)`.
  Convert only at the boundary (see `datasets/geometry.py` and `datasets/nearby.py`).
- Add tests in each app's `tests.py` for permissions, validation, and public API
  behaviour. Run `make test` before you finish.

## Adding a new app

1. Create `apps/<name>/` with an `apps.py` `AppConfig` whose `name` is `apps.<name>`.
2. Register that config in `INSTALLED_APPS`.
3. Add `apps/<name>/urls.py` with `app_name` and named patterns, then `include()`
   it from [config/urls.py](../config/urls.py) under `/api/v1/`.
4. Add an `apps/<name>/AGENTS.md` describing what the app owns and its invariants,
   and link it from the table above.
