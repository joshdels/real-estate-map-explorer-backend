# Production deployment

How to run the Smart Property Solutions backend in production. For the full variable list
see [CONFIGURATION.md](CONFIGURATION.md).

> No deployment infrastructure (Dockerfiles, CI, IaC) is committed yet — by
> project policy it is added only when requested. This document describes the
> runtime contract an operator must satisfy.

## Settings module

The WSGI and ASGI entrypoints default to `config.settings.prod`, which:

- refuses to start unless `DJANGO_SECRET_KEY` is set (not the local default);
- refuses to start unless `B2_BUCKET_NAME` is set;
- trusts `X-Forwarded-Proto` for HTTPS behind a proxy;
- sets `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE`.

`DEBUG` is `False` in `base`, so production inherits it.

## Host requirements

- PostgreSQL with the **PostGIS** extension.
- **GDAL** and **GEOS** available on the host (GeoDjango links against them). The
  production `Dockerfile` already installs them.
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
ACCOUNT_EMAIL_VERIFICATION=none
B2_BUCKET_NAME=smart-property-solutions-media
B2_REGION=us-west-004
B2_KEY_ID=<B2 keyID>
B2_APPLICATION_KEY=<B2 applicationKey>
```

Route and nearby-place work runs synchronously in the web request, so a single
web service is all that is needed — no broker, no worker. A dataset `PUT` that
adds listings is correspondingly slower because it blocks on that work, which is
acceptable at current low traffic. Note that free Render blocks standard SMTP
ports; the example disables mandatory email verification until an HTTP-based
transactional email provider is integrated.

The container startup script loads production variables from
`/etc/secrets/.env.prod` (a Render secret file) or `/app/.env.prod`. Never commit
the real file; copy `.env.prod.example` and store its contents as a secret file.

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
.docker/start-production.sh
```

`.docker/start-production.sh` runs migrations, collects static files, and then serves
the app with gunicorn. Route and nearby-place building happens inside the web
process on each dataset write, so no separate worker command is needed.

## Media

Uploaded property images are stored in **Backblaze B2** through django-storages'
S3-compatible backend (enabled once `B2_BUCKET_NAME` is set). The `B2_*`
variables map onto the `AWS_S3_*` setting names the backend reads internally;
they do not imply Amazon S3. Static files use WhiteNoise, so `collectstatic` runs
at container start and the app serves `STATIC_ROOT` itself.

```dotenv
B2_BUCKET_NAME=smart-property-solutions-media
B2_REGION=us-west-004
B2_KEY_ID=<B2 keyID>
B2_APPLICATION_KEY=<B2 applicationKey>
```

Use the region shown for your bucket in the Backblaze console (the `004` above is
only an example); the S3 endpoint `https://s3.<region>.backblazeb2.com` is derived
from it automatically. Create the application key scoped to that bucket. To serve
media over a CDN or the B2 friendly URL, set `B2_CUSTOM_DOMAIN`; to point at a
different S3-compatible endpoint, set `B2_ENDPOINT_URL`.

## Security checklist

- [ ] `DJANGO_SECRET_KEY` set to a strong random value, kept in the environment.
- [ ] `DJANGO_ALLOWED_HOSTS` lists only your real hostnames.
- [ ] `JWT_AUTH_SECURE=true` (HTTPS enforced end to end).
- [ ] TLS terminated upstream; `X-Forwarded-Proto` forwarded to the app.
- [ ] `CORS_ALLOWED_ORIGINS` / `CSRF_TRUSTED_ORIGINS` list only trusted origins.
- [ ] `manage.py check --deploy` passes with no critical warnings.
- [ ] Database, OAuth, and AWS credentials come only from the environment.
