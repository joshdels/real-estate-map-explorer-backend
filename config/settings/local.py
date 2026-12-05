import os

from .base import *  # noqa: F403

DEBUG = True
ACCOUNT_EMAIL_VERIFICATION = "optional"
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Run Celery tasks inline in development so route geometry is built without a
# Redis broker or a separate worker. Set CELERY_TASK_ALWAYS_EAGER=false and run
# `celery -A config worker` to exercise the real background flow.
CELERY_TASK_ALWAYS_EAGER = os.getenv("CELERY_TASK_ALWAYS_EAGER", "true").lower() == "true"
