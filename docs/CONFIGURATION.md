# Configuration reference

Every environment variable the backend reads. Keep all secrets in environment
variables (or the ignored local `.env`) — never in tracked files, tests,
`.env.example`, or command output.

Settings modules live in `config/settings/`:

| Module | Used by | Purpose |
| --- | --- | --- |
| `config.settings.base` | both | Shared configuration. `DEBUG = False`. |
| `config.settings.local` | `manage.py`, Celery | Development: `DEBUG=True`, console email, Celery eager. |
| `config.settings.prod` | `wsgi.py`, `asgi.py` | Deployment: enforces secrets, secure cookies. |

Override the active module with `DJANGO_SETTINGS_MODULE`.

## Core

| Variable | Default | Notes |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | `unsafe-local-development-key` | **Required in production** — prod refuses to start with the default. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hostnames. |
| `DATABASE_URL` | `sqlite:///db.sqlite3` | Use a `postgresql://` URL; the PostGIS engine is selected automatically. |

## CORS and CSRF

| Variable | Default | Notes |
| --- | --- | --- |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000` | Comma-separated. Credentials are always allowed. |
| `CSRF_TRUSTED_ORIGINS` | `http://localhost:3000` | Comma-separated. Must list the exact frontend origin. |

## Authentication cookies (JWT)

JWT access and refresh tokens are stored in HTTP-only cookies
(`open_lot_access`, `open_lot_refresh`). Access tokens live 60 minutes, refresh
tokens 7 days and rotate.

| Variable | Default | Notes |
| --- | --- | --- |
| `JWT_AUTH_SECURE` | `false` | Set `true` in production (HTTPS-only cookies). |
| `JWT_AUTH_SAMESITE` | `Lax` | Use same-site subdomains for the frontend and API when possible. |

## Social login (parked)

Google and Facebook login code ships but its routes are disabled unless
`ENABLE_SOCIAL_AUTH=true`. See [MIGRATION.md](MIGRATION.md#enabling-social-login).

| Variable | Default | Notes |
| --- | --- | --- |
| `ENABLE_SOCIAL_AUTH` | `false` | Exposes `POST /api/v1/auth/google/` and `/facebook/`. |
| `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` | — | Set both, or configure a `SocialApp` in admin — not both. |
| `FACEBOOK_OAUTH_CLIENT_ID` / `FACEBOOK_OAUTH_CLIENT_SECRET` | — | Same as above. |

## Media storage (S3)

Local development stores uploads under `media/`. In production, media is stored
in **Backblaze B2** through django-storages' S3-compatible backend (enabled once
`AWS_STORAGE_BUCKET_NAME` is set). The `AWS_*` names are what the backend and
boto3 expect — they do not imply AWS.

| Variable | Default | Notes |
| --- | --- | --- |
| `AWS_STORAGE_BUCKET_NAME` | — | **Required in production.** Presence enables S3 storage. |
| `AWS_S3_REGION_NAME` | `ap-southeast-1` | — |
| `AWS_S3_ENDPOINT_URL` | — | Your Backblaze B2 S3 endpoint; leave unset to target AWS S3 instead. |
| `AWS_S3_CUSTOM_DOMAIN` | — | Optional CDN / custom domain for media URLs. |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | — | Read by boto3. For B2, use the keyID / applicationKey. |

AWS credentials come from the standard boto3 environment or instance-role chain.
For **Backblaze B2**, set `AWS_S3_ENDPOINT_URL` to the bucket's S3 endpoint (e.g.
`https://s3.us-west-004.backblazeb2.com`) and use a B2 application key as the
credentials — see [PRODUCTION.md](PRODUCTION.md#backblaze-b2). The bucket must
allow the resulting public media URLs to be read by buyers.

## Background tasks (Celery)

| Variable | Default | Notes |
| --- | --- | --- |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Broker for the route-geometry task. |
| `CELERY_RESULT_BACKEND` | — | Optional result backend. |
| `CELERY_TASK_ALWAYS_EAGER` | `false` (base), `true` (local) | When true, tasks run inline with no broker. |
