.DEFAULT_GOAL := run

ifneq (,$(wildcard .env))
include .env
export
endif

.PHONY: run worker migrate migrations seed-local backfill-nearby test lint check

# Local development: Celery tasks run eagerly (see config/settings/local.py), so
# no Redis or worker is needed. Route and nearby geometry is built inline.
run:
	uv run python manage.py runserver

# Production (or to exercise the real background flow locally): run Redis as the
# broker and this worker. Production settings do not run tasks eagerly, so a
# worker must be running for dataset writes to build route and nearby geometry.
#   redis-server        # start the broker (prod uses a managed Redis)
#   make worker         # start the worker
worker:
	uv run celery -A config worker -l info

migrate:
	uv run python manage.py migrate

migrations:
	uv run python manage.py makemigrations

seed-local:
	uv run python manage.py seed_dataset ../real-estate-map-explorer/public/data/data.json
	uv run python manage.py seed_local_accounts
	uv run python manage.py backfill_nearby

backfill-nearby:
	uv run python manage.py backfill_nearby

test:
	uv run python manage.py test

lint:
	uv run ruff check .

check:
	uv run python manage.py check
