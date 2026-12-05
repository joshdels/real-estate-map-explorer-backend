import os

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

if SECRET_KEY == "unsafe-local-development-key":  # noqa: F405
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is required in production")
if not B2_BUCKET_NAME:  # noqa: F405
    raise ImproperlyConfigured("B2_BUCKET_NAME is required in production")
if not B2_REGION and not os.getenv("B2_ENDPOINT_URL"):  # noqa: F405
    raise ImproperlyConfigured("B2_REGION is required in production (or set B2_ENDPOINT_URL)")

# Derived data (route lines, nearby places) is rebuilt synchronously on the
# dataset write path, so no broker or background worker is deployed.

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
