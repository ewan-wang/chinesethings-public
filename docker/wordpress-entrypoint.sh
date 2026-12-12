#!/usr/bin/env bash
set -Eeuo pipefail

upstream_entrypoint=/usr/local/bin/docker-entrypoint.sh
bootstrap_script=/usr/local/bin/bootstrap-chinesethings-wordpress.php

if [[ "${1:-}" != "apache2-foreground" ]]; then
  exec "$upstream_entrypoint" "$@"
fi

"$upstream_entrypoint" "$@" &
web_pid=$!
cleanup() {
  kill "$web_pid" 2>/dev/null || true
  wait "$web_pid" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

attempt=0
until php "$bootstrap_script" >/dev/null 2>&1; do
  if ! kill -0 "$web_pid" 2>/dev/null; then
    wait "$web_pid"
    echo "WordPress runtime exited during first-run initialization" >&2
    exit 1
  fi
  attempt=$((attempt + 1))
  if (( attempt >= 60 )); then
    echo "WordPress first-run initialization failed; refusing to serve the setup wizard" >&2
    exit 1
  fi
  sleep 5
done

wait "$web_pid"
