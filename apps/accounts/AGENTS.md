# apps/accounts — users, roles, and authentication

Owns the custom user model, roles, provider assignment, and the authentication
endpoints mounted at `/api/v1/auth/`. Read the root [AGENTS.md](../../AGENTS.md)
and [apps/AGENTS.md](../AGENTS.md) first.

## Layout

| File | Role |
| --- | --- |
| `models.py` | `User` (email login, `role`, `provider_id`). `AUTH_USER_MODEL = accounts.User`. |
| `managers.py` | `UserManager` — email-based `create_user` / `create_superuser` (no username). |
| `serializers.py` | `UserSerializer` extends dj-rest-auth's details serializer; exposes `role` and `provider_id` read-only. |
| `views.py` | `GoogleLogin` / `FacebookLogin` social adapters (only wired when social auth is on). |
| `urls.py` | Includes `dj_rest_auth` + registration URLs; adds social routes behind `ENABLE_SOCIAL_AUTH`. |

## The user model

- Login is by **email**: `username` is removed, `USERNAME_FIELD = "email"`, and
  `email` is unique. `allauth` is configured for email-only login/signup in
  `config/settings/base.py` (`ACCOUNT_LOGIN_METHODS = {"email"}`).
- `role` is one of `administrator`, `employee`, `client` (the `Role` choices);
  new users default to `client`.
- `provider_id` links a `client` to the provider record it may edit in the blob
  dataset. It is **read-only** over the API — clients never set their own
  provider. The datasets app reads `request.user.provider_id` to authorize writes
  (see [apps/datasets/AGENTS.md](../datasets/AGENTS.md)).

## Rules

- Keep `role` and `provider_id` read-only in every user-facing serializer. A user
  must not be able to escalate their role or reassign their provider via the API.
- Authentication is cookie-based JWT (`dj-rest-auth` with `USE_JWT`). Tokens live
  in HTTP-only cookies `open_lot_access` / `open_lot_refresh`; the frontend never
  sees the raw token. Do not switch the frontend to header/bearer auth without
  updating CORS/CSRF and the frontend docs together.
- Google/Facebook login ships but is **parked**: the routes exist only when
  `ENABLE_SOCIAL_AUTH=true`. Keep the adapters working but do not make social auth
  the default first-stage login.
- Never commit real OAuth credentials. They come from environment variables
  (`GOOGLE_OAUTH_CLIENT_ID`/`_SECRET`, `FACEBOOK_OAUTH_CLIENT_ID`/`_SECRET`).

## Local identities

`make seed-local` runs `management/commands/seed_local_accounts.py`, creating
three fixtures with password `LocalDemo123!`:

| Email | Role | Provider |
| --- | --- | --- |
| `admin@example.test` | administrator | — |
| `staff@example.test` | employee | — |
| `provider@example.test` | client | `provider-coastal` |

These are development-only. Never reuse the password or seed command outside
local development.

## Tests

`tests.py` covers registration, login, the role/provider read-only guarantee, and
that social routes appear only when enabled. Add a test whenever you touch role
handling or the serializer field set.
