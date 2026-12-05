# core/ — shared templates and resources

Project-wide templates and shared resources. **`core/` is not a Django app** — it
has no `AppConfig` and is not in `INSTALLED_APPS`. Read the root
[AGENTS.md](../AGENTS.md) first.

## Layout

| Path | Role |
| --- | --- |
| `templates/_base.html` | Base template other server-rendered pages extend. |
| `templates/404.html` | Project 404 page. |

`config/settings/base.py` registers `core/templates` in the template `DIRS`, so
these resolve across the project.

## Rules

- This is for cross-cutting, non-app resources only. Anything that belongs to a
  feature goes in that app under `apps/`.
- The product is an API consumed by the Next.js frontend; keep server-rendered
  HTML minimal. Shared frontend assets live in `static/`, not here.
