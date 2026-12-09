#!/bin/sh
set -e
if [ "$1" = "gunicorn" ]; then
  python manage.py migrate --noinput
  python manage.py collectstatic --noinput >/dev/null
  # En Render (sin consola en el plan gratis): carga los datos de demo si la base está vacía.
  if [ "$CARGAR_DEMO" = "1" ]; then python manage.py cargar_demo; fi
  # Sin servicio aparte para el scheduler: reenvía pendientes cada 5 min dentro del mismo contenedor.
  if [ "$SCHEDULER_EN_WEB" = "1" ]; then python manage.py reenviar_pendientes --cada 300 & fi
  exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" \
       --workers "${WEB_CONCURRENCY:-3}" --timeout 90
fi
exec "$@"
