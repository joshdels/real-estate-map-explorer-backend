#!/bin/sh
set -eu

if [ -f /etc/secrets/.env.prod ]; then
    set -a
    . /etc/secrets/.env.prod
    set +a
elif [ -f /app/.env.prod ]; then
    set -a
    . /app/.env.prod
    set +a
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput

exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-10000}" \
    --workers "${WEB_CONCURRENCY:-2}" \
    --timeout "${GUNICORN_TIMEOUT:-120}" \
    --access-logfile - \
    --error-logfile -
