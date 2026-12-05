# apps/media_uploads — property image uploads

Owns the single authenticated endpoint that accepts a property image and returns a
stored URL. Read the root [AGENTS.md](../../AGENTS.md) and
[apps/AGENTS.md](../AGENTS.md) first.

## Layout

| File | Role |
| --- | --- |
| `views.py` | `PropertyImageUploadView` — multipart `POST`, authenticated only. |
| `serializers.py` | `PropertyImageUploadSerializer` — validates the uploaded image. |
| `urls.py` | `POST /api/v1/media/images` (named `property-image`). |

This app has **no models and no migrations** — files go to the configured storage
backend, not the database.

## Endpoint

`POST /api/v1/media/images` — `multipart/form-data` with an `image` field.
Requires an authenticated session (cookie JWT). Returns `201` with:

```json
{ "url": "http://127.0.0.1:8000/media/property-media/<uuid>.jpg" }
```

The frontend stores that `url` on the listing in the dataset blob.

## Rules

- **Authenticated only** (`IsAuthenticated`). Never make upload public.
- Filenames are randomized (`uuid4().hex` + the original suffix) under
  `property-media/`; never trust or reuse the client's filename, and never
  overwrite by name.
- Storage is pluggable: local `MEDIA_ROOT` in development, S3-compatible object
  storage in production when `AWS_STORAGE_BUCKET_NAME` is set (see
  `config/settings/base.py`). Use `default_storage` so both paths work unchanged.
- Validate type/size in the serializer, not the view. If you add constraints
  (max size, allowed content types), put them there and add a test.

## Tests

`tests.py` covers auth enforcement and a successful upload. Add a case for any new
validation rule.
