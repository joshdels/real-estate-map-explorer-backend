# Production deployment

How to run the Smart Property Solutions backend in production. For the full variable list
see [CONFIGURATION.md](CONFIGURATION.md).

> No deployment infrastructure (Dockerfiles, CI, IaC) is committed yet — by
> project policy it is added only when requested. This document describes the
> runtime contract an operator must satisfy.

## Settings module

The WSGI and ASGI entrypoints default to `config.settings.prod`, which:

- refuses to start unless `DJANGO_SECRET_KEY` is set (not the local default);
- refuses to start unless `AWS_STORAGE_BUCKET_NAME` is set;
- trusts `X-Forwarded-Proto` for HTTPS behind a proxy;
- sets `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE`.

`DEBUG` is `False` in `base`, so production inherits it.

## Host requirements

- PostgreSQL with the **PostGIS** extension.
- **GDAL** and **GEOS** available on the host (GeoDjango links against them).
- Redis, reachable at `CELERY_BROKER_URL`, for the background worker.
- A Backblaze B2 bucket (S3-compatible) whose public media URLs buyers can read.

## Required environment

At minimum, set:

```dotenv
DJANGO_SECRET_KEY=<a long random value>
DJANGO_ALLOWED_HOSTS=api.example.com
DATABASE_URL=postgresql://user:password@db-host:5432/smart_property_solutions
CORS_ALLOWED_ORIGINS=https://example.com
CSRF_TRUSTED_ORIGINS=https://example.com
JWT_AUTH_SECURE=true
JWT_AUTH_SAMESITE=Lax
AWS_STORAGE_BUCKET_NAME=smart-property-solutions-media
AWS_S3_REGION_NAME=us-west-004
AWS_S3_ENDPOINT_URL=https://s3.us-west-004.backblazeb2.com
AWS_ACCESS_KEY_ID=<B2 keyID>
AWS_SECRET_ACCESS_KEY=<B2 applicationKey>
CELERY_BROKER_URL=redis://redis-host:6379/0
```

Media is stored in **Backblaze B2** via its S3-compatible API — see
[Media](#media) below.

Serve the frontend and API on same-site subdomains when possible so the
HTTP-only auth cookies work without cross-site relaxation.

## Deploy steps

```bash
export DJANGO_SETTINGS_MODULE=config.settings.prod

uv sync --no-dev
uv run python manage.py check --deploy
uv run python manage.py migrate
uv run python manage.py collectstatic --noinput
```

`migrate` enables the `postgis` extension and creates the geometry tables; the
database role needs permission to create extensions (or enable PostGIS first).

## Run the services

Web (WSGI) — any WSGI server, e.g. gunicorn:

```bash
uv run gunicorn config.wsgi:application --bind 0.0.0.0:8000
```

Background worker (required for route geometry):

```bash
uv run celery -A config worker -l info
```

Without a worker, set `CELERY_TASK_ALWAYS_EAGER=true` to run route-building
inline on the request path — simpler, but it blocks the dataset write.

## Media

Uploaded property images are stored in **Backblaze B2** through django-storages'
S3-compatible backend (enabled once `AWS_STORAGE_BUCKET_NAME` is set). The
`AWS_*` variable names are what the backend and boto3 expect — they do not imply
AWS. Static files use Django's static files storage, so run `collectstatic` and
serve `STATIC_ROOT` from your web server or CDN.

```dotenv
AWS_STORAGE_BUCKET_NAME=smart-property-solutions-media
AWS_S3_REGION_NAME=us-west-004
AWS_S3_ENDPOINT_URL=https://s3.us-west-004.backblazeb2.com
AWS_ACCESS_KEY_ID=<B2 keyID>
AWS_SECRET_ACCESS_KEY=<B2 applicationKey>
```

Use the region and endpoint shown for your bucket in the Backblaze console (the
`004` above is only an example), and create the application key scoped to that
bucket. To serve media over a CDN or the B2 friendly URL, set
`AWS_S3_CUSTOM_DOMAIN`. (Clearing `AWS_S3_ENDPOINT_URL` would target AWS S3
instead.)

## Security checklist

- [ ] `DJANGO_SECRET_KEY` set to a strong random value, kept in the environment.
- [ ] `DJANGO_ALLOWED_HOSTS` lists only your real hostnames.
- [ ] `JWT_AUTH_SECURE=true` (HTTPS enforced end to end).
- [ ] TLS terminated upstream; `X-Forwarded-Proto` forwarded to the app.
- [ ] `CORS_ALLOWED_ORIGINS` / `CSRF_TRUSTED_ORIGINS` list only trusted origins.
- [ ] `manage.py check --deploy` passes with no critical warnings.
- [ ] Database, OAuth, and AWS credentials come only from the environment.
