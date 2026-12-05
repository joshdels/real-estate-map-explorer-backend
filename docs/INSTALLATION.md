# Installation (local development)

Local development guide for the Smart Property Solutions backend. For deploying, see
[PRODUCTION.md](PRODUCTION.md). For every environment variable, see
[CONFIGURATION.md](CONFIGURATION.md).

## Prerequisites

| Tool | Version | Notes |
| --- | --- | --- |
| Python | 3.12 | Managed by `uv`. |
| [uv](https://docs.astral.sh/uv/) | latest | Installs dependencies and runs commands. |
| PostgreSQL | 14+ | With the **PostGIS** extension. Required for lot/route geometry. |
| GDAL + GEOS | system libs | Needed by GeoDjango. |
| Redis | 5+ | Optional locally — Celery runs inline by default. |

### Installing the system libraries

```bash
# Debian / Ubuntu
sudo apt install postgresql postgis gdal-bin libgdal-dev

# macOS (Homebrew)
brew install postgresql postgis gdal
```

> A SQLite fallback keeps `make check` usable without a database, but the
> geometry endpoints (`lots.geojson`, `routes.geojson`) require PostgreSQL +
> PostGIS.

## Setup

```bash
uv sync                 # install dependencies into .venv
cp .env.example .env     # then edit DATABASE_URL and secrets
make migrate            # create tables + enable the postgis extension
make run                # http://127.0.0.1:8000
```

The `make` targets load the ignored local `.env` automatically. Direct
`uv run python manage.py ...` commands do **not**, so use the `make` targets or
export the variables first.

`manage.py` and the Celery app default to `config.settings.local`
(`DEBUG=True`, console email backend, Celery eager).

## Create a PostGIS database

```bash
createdb smart_property_solutions
psql -d smart_property_solutions -c "CREATE EXTENSION IF NOT EXISTS postgis;"
```

Point `DATABASE_URL` at it in `.env`:

```dotenv
DATABASE_URL=postgresql://user:password@localhost:5432/smart_property_solutions
```

The `datasets` migrations also enable the `postgis` extension, so `make migrate`
will create it if your database role has permission.

## Seed demo data

```bash
make seed-local
```

This imports the sibling frontend's fictional dataset (listings, coordinates,
polygons) and creates three repeatable local accounts, each with the
**local-only** password `LocalDemo123!`:

| Email | Role |
| --- | --- |
| `admin@example.test` | administrator |
| `staff@example.test` | employee |
| `provider@example.test` | client, assigned to `provider-coastal` |

Never use these passwords outside local development.

## Verify

```bash
make check     # Django system checks
make test      # test suite
make lint      # ruff
```

Then open the interactive API docs at <http://127.0.0.1:8000/api/docs/>.

## Connect the Next.js frontend

The frontend repo is expected at the sibling path `../real-estate-map-explorer`.
Set this in its local environment:

```dotenv
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
```

Run the backend on port 8000 and the frontend on port 3000. The default settings
allow `http://localhost:3000` for credentialed CORS and CSRF. If the frontend is
opened as `http://127.0.0.1:3000`, add that exact origin to both
`CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` — origins are not
interchangeable.

For the full consumption guide — the cookie-auth flow, CSRF, and every endpoint
with examples — see [FRONTEND.md](FRONTEND.md).

## Background tasks (Celery)

Route line geometry is built off the request path by the Celery task
`datasets.build_route_geometries`. Locally, `CELERY_TASK_ALWAYS_EAGER=true` runs
it inline, so no broker is needed. To exercise the real background flow:

```bash
# terminal 1: broker
redis-server

# terminal 2: worker (loads config.settings.local)
CELERY_TASK_ALWAYS_EAGER=false uv run celery -A config worker -l info
```

With the worker running, a dataset `PUT` enqueues the task and returns at once;
the worker writes `datasets_routegeometry` and the map reads it from
`/api/v1/routes.geojson`.
