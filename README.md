# Smart Property Solutions Backend

Django REST Framework backend for the Smart Property Solutions Next.js app. It is
the single source of truth: data lives in **PostgreSQL + PostGIS** and is served
through a temporary whole-dataset JSON contract while the domain is normalized
into tables. There is no Supabase — the stack is Django + PostGIS only.

- **Stack:** Python 3.12 · Django 5.2 · DRF · PostgreSQL/PostGIS · Celery · uv · Ruff
- **Auth:** email/password via `django-allauth` + `dj-rest-auth`, with JWT in
  HTTP-only cookies. Google/Facebook login ships but is parked.

## Quick start

```bash
uv sync
cp .env.example .env     # set DATABASE_URL (PostGIS) and secrets
make migrate
make seed-local          # demo data + local accounts (optional)
make run                 # http://127.0.0.1:8000
```

Requires PostgreSQL + PostGIS and the GDAL/GEOS system libraries. Full steps,
prerequisites, and frontend wiring are in [docs/INSTALLATION.md](docs/INSTALLATION.md).

## Documentation

| Doc | What it covers |
| --- | --- |
| [Installation](docs/INSTALLATION.md) | Local setup, prerequisites, seeding, frontend connection, Celery. |
| [Configuration](docs/CONFIGURATION.md) | Every environment variable and settings module. |
| [API reference](docs/API.md) | Endpoints, the dataset contract, and auth paths. |
| [Migration plan](docs/MIGRATION.md) | Blob → normalized stages and the dataset write rules. |
| [Production](docs/PRODUCTION.md) | Deployment runtime contract, services, and security checklist. |

Interactive API docs run with the server: Swagger at `/api/docs/`, ReDoc at
`/api/redoc/`, OpenAPI schema at `/api/schema/`.

## Commands

All work goes through the Makefile (it loads the local `.env`):

| Command | Does |
| --- | --- |
| `make run` | Run the development server. |
| `make migrate` / `make migrations` | Apply / create database migrations. |
| `make seed-local` | Load the demo dataset and local accounts. |
| `make backfill-nearby` | Fetch and store OpenStreetMap nearby places for all listings. |
| `make check` | Django system checks. |
| `make test` | Run the test suite. |
| `make lint` | Run Ruff. |

## License

See [LICENSE](LICENSE).
