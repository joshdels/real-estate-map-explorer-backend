# Configuration reference

Every environment variable the backend reads. Keep all secrets in environment
variables (or the ignored local `.env`) — never in tracked files, tests,
`.env.example`, or command output.

Settings modules live in `config/settings/`:

| Module | Used by | Purpose |
| --- | --- | --- |
| `config.settings.base` | both | Shared configuration. `DEBUG = False`. |
| `config.settings.local` | `manage.py` | Development: `DEBUG=True`, console email. |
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
| `ACCOUNT_EMAIL_VERIFICATION` | `mandatory` | Use `none` only for an initial deployment without a transactional email provider. |

## Social login (parked)

Google and Facebook login code ships but its routes are disabled unless
`ENABLE_SOCIAL_AUTH=true`. See [MIGRATION.md](MIGRATION.md#enabling-social-login).

| Variable | Default | Notes |
| --- | --- | --- |
| `ENABLE_SOCIAL_AUTH` | `false` | Exposes `POST /api/v1/auth/google/` and `/facebook/`. |
| `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` | — | Set both, or configure a `SocialApp` in admin — not both. |
| `FACEBOOK_OAUTH_CLIENT_ID` / `FACEBOOK_OAUTH_CLIENT_SECRET` | — | Same as above. |

## Media storage (Backblaze B2)

Local development stores uploads under `media/`. In production, media is stored
in **Backblaze B2** through django-storages' S3-compatible backend (enabled once
`B2_BUCKET_NAME` is set). These `B2_*` variables map onto the `AWS_S3_*` setting
names the backend reads internally; they do not imply Amazon S3.

| Variable | Default | Notes |
| --- | --- | --- |
| `B2_BUCKET_NAME` | — | **Required in production.** Presence enables B2 storage. |
| `B2_REGION` | — | **Required in production.** The bucket's region; also derives the endpoint. |
| `B2_KEY_ID` / `B2_APPLICATION_KEY` | — | B2 application key credentials. |
| `B2_ENDPOINT_URL` | derived | Defaults to `https://s3.<B2_REGION>.backblazeb2.com`. Set only to override. |
| `B2_CUSTOM_DOMAIN` | — | Optional CDN / custom domain for media URLs. |

You normally set only `B2_BUCKET_NAME`, `B2_REGION`, `B2_KEY_ID`, and
`B2_APPLICATION_KEY` — the S3 endpoint is derived from the region. See
[PRODUCTION.md](PRODUCTION.md#backblaze-b2). The bucket must allow the resulting
public media URLs to be read by buyers.

## Derived data

Route lines and nearby places are rebuilt synchronously on the dataset write
path (`apps/datasets/tasks.py`). There is no broker, worker, or related
configuration.
