#!/usr/bin/env bash
# Container start: migrate, then run the API and the Celery worker side by side.
# If either one exits, stop the other and exit, so the host restarts the container.
set -euo pipefail

python -m alembic upgrade head

# No proxy headers: the client can forge them. CLIENT_IP_HEADER names the one to trust (D37).
python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" \
  --no-proxy-headers &
# The "without" flags cut idle traffic to Redis; one worker has no peers to talk to.
python -m celery -A app.worker worker --pool=solo --loglevel=info \
  --without-gossip --without-mingle --without-heartbeat &

stop() {
  kill $(jobs -p) 2>/dev/null || true
  wait
}
trap 'stop; exit 0' TERM INT

status=0
wait -n || status=$?
echo "A process exited with status $status; stopping the container." >&2
stop
exit $((status == 0 ? 1 : status))
