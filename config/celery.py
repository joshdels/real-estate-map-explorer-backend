"""Celery application for background work (route geometry building).

The worker runs separately from the web process so dataset writes return
immediately and route computation cannot block or conflict with the frontend.
In local development and tests the task runs eagerly (see settings), so no
broker is required; a Redis broker is used when the worker is run for real.
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
