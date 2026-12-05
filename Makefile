.DEFAULT_GOAL := run

ifneq (,$(wildcard .env))
include .env
export
endif

.PHONY: run migrate migrations seed-local backfill-nearby test lint check

# Route and nearby geometry is rebuilt inline on the dataset write path, so there
# is no broker or background worker to run.
run:
	uv run python manage.py runserver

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
