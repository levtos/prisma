#!/bin/sh
set -eu
umask 077
mkdir -p /data/secrets
chown -R 10001:10001 /data
chmod 0700 /data/secrets
find /data/secrets -type f -exec chmod 0600 {} \;

# Python guard under its own identity: no capability, no group and nothing of this
# environment (it holds the Supervisor token). Should any step fail, only Python stays
# locked. The loop brings a stopped guard back; Prisma never waits for it.
start_python_guard() {
  install -d -m 0755 -o 10002 -g 10002 /run/prisma-worker || return 0
  env -i PATH="$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    setpriv --reuid=10002 --regid=10002 --clear-groups --no-new-privs \
    --inh-caps=-all --bounding-set=-all \
    sh -c 'umask 022; cd /; while :; do
      python -P -s -m prisma_worker.guard --socket /run/prisma-worker/guard.sock \
        --libraries /opt/prisma-libraries --client 10001 || true
      sleep 5
    done' &
}
start_python_guard

exec setpriv --reuid=10001 --regid=10001 --init-groups python -m core_contracts.app
