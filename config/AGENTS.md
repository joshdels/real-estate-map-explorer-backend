# config/ — Django project configuration

Django configuration only: settings, URL root, and WSGI/ASGI entrypoints.
**No business logic or models live here** — those belong in `apps/`.
Read the root [AGENTS.md](../AGENTS.md) first.

## Layout

| File | Role |
| --- | --- |
| `settings/base.py` | Shared settings: apps, DRF, auth (cookie JWT), CORS/CSRF, storage, spatial DB. |
| `settings/local.py` | Development overrides: `DEBUG=True`, relaxed cookies. |
| `settings/prod.py` | Production hardening: secure cookies, HTTPS, strict hosts. |
| `urls.py` | Root URLconf: admin, OpenAPI docs, and the versioned `/api/v1/` includes. |
| `wsgi.py` / `asgi.py` | Server entrypoints. |

## Settings layering

`DJANGO_SETTINGS_MODULE` selects the module; everything imports from `base.py`.

- `base.py` is safe-by-default: `DEBUG=False`, secure cookie flags driven by env
  vars. It must stay importable even without a database (a sqlite fallback keeps
  `manage.py check` working; **spatial features still require PostgreSQL + PostGIS**).
- `local.py` turns on `DEBUG` and loosens cookie/CORS settings for
  `http://localhost:3000`.
- `prod.py` enforces secure, SameSite cookies, HTTPS redirects, and real
  `ALLOWED_HOSTS`. Add deployment hardening here — but **not deployment
  infrastructure** (that waits until requested, per the root rules).

## Rules

- **Secrets come from environment variables only** — `DJANGO_SECRET_KEY`, the
  database URL, OAuth client IDs/secrets, S3 credentials. Never hardcode them and
  never read the ignored local `.env` into tracked files.
- When you add a setting, document it in [docs/CONFIGURATION.md](../docs/CONFIGURATION.md)
  and give it a safe default in `base.py`.
- Auth is cookie-based JWT: cookies `open_lot_access` / `open_lot_refresh`,
  HTTP-only, with `JWT_AUTH_SAMESITE` / `JWT_AUTH_SECURE` from the environment.
  The access token lives 60 minutes on purpose (a 5-minute token silently broke
  authenticated writes); keep it usable and keep refresh-token rotation on.
- **CORS and CSRF origins are exact and not interchangeable.** `localhost:3000`
  and `127.0.0.1:3000` are different origins — add each one you need to both
  `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS`. `CORS_ALLOW_CREDENTIALS` is
  on because the frontend sends cookies.
- Keep `/api/v1/` versioning and named URL includes in `urls.py`. New apps are
  `include()`d here.

## Derived data

There is no broker or background worker. The dataset's derived data (route lines
and nearby places) is rebuilt synchronously on the write path by plain functions
in each app's `tasks.py` (currently only `apps/datasets`). See
[apps/datasets/AGENTS.md](../apps/datasets/AGENTS.md) for what they do.
