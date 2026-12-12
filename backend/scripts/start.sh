#!/bin/sh
# Container start-up (Dockerfile CMD): migrate, optionally reset the public demo, then serve.
# The server only starts listening after the migrations succeed, and Render only sends
# traffic once /health/ready passes, so no request ever sees an old schema.
set -eu

# Render sets RENDER_EXTERNAL_URL (https://<service>.onrender.com). It is the app's public
# origin for the Origin checks unless PUBLIC_ORIGIN is set explicitly (e.g. a custom domain).
PUBLIC_ORIGIN="${PUBLIC_ORIGIN:-${RENDER_EXTERNAL_URL:-}}"
export PUBLIC_ORIGIN

alembic upgrade head

# Public demo (ADR-024): reset only the demo-owned accounts, events and bookings on every
# start. The reset refuses, changing nothing, if a real customer has booked a demo event;
# the app still starts, because a stale demo is better than no app.
if [ "${SEED_DEMO_ON_START:-false}" = "true" ]; then
  python -m app.cli seed-demo --allow-production \
    || echo "Demo reset skipped (reason above); starting with the existing data."
fi

exec python -m app.serve --host 0.0.0.0 --port "${PORT:-10000}"
