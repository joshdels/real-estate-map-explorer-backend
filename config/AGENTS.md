# config/ — Django project configuration

Django configuration only: settings, URL root, WSGI/ASGI entrypoints, and the
Celery app. **No business logic or models live here** — those belong in `apps/`.
Read the root [AGENTS.md](../AGENTS.md) first.

## Layout

| File | Role |
| --- | --- |
| `settings/base.py` | Shared settings: apps, DRF, auth (cookie JWT), CORS/CSRF, Celery, storage, spatial DB. |
| `settings/local.py` | Development overrides: `DEBUG=True`, eager Celery, relaxed cookies. |
| `settings/prod.py` | Production hardening: secure cookies, HTTPS, strict hosts. |
| `urls.py` | Root URLconf: admin, OpenAPI docs, and the versioned `/api/v1/` includes. |
| `celery.py` | The Celery app (`config.celery.app`), autodiscovering each app's `tasks.py`. |
| `__init__.py` | Imports the Celery app so `shared_task` is registered on Django startup. |
| `wsgi.py` / `asgi.py` | Server entrypoints. |

## Settings layering

`DJANGO_SETTINGS_MODULE` selects the module; everything imports from `base.py`.

- `base.py` is safe-by-default: `DEBUG=False`, secure cookie flags driven by env
  vars. It must stay importable even without a database (a sqlite fallback keeps
  `manage.py check` working; **spatial features still require PostgreSQL + PostGIS**).
- `local.py` turns on `DEBUG`, sets `CELERY_TASK_ALWAYS_EAGER=true` so no broker is
  needed, and loosens cookie/CORS settings for `http://localhost:3000`.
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

## Celery

`config/celery.py` builds the app and `config/__init__.py` imports it so tasks
register at startup. Tasks themselves live in each app's `tasks.py`
(currently only `apps/datasets`). Run a worker with
`celery -A config worker -l info`; broker is `CELERY_BROKER_URL` (default local
Redis). See [apps/datasets/AGENTS.md](../apps/datasets/AGENTS.md) for what the
tasks do.
