#!/usr/bin/env bash
set -Eeuo pipefail

arch=${1:?usage: smoke.sh amd64|arm64}
case "$arch" in
  amd64|arm64) ;;
  *) echo "Unsupported smoke-test architecture: $arch" >&2; exit 2 ;;
esac
image=chinesethings-ci:smoke
expected_docker_arch=$arch
actual_docker_arch=$(docker image inspect --format '{{.Architecture}}' "$image")
[[ "$actual_docker_arch" == "$expected_docker_arch" ]] || {
  printf 'Built image has architecture %s; expected %s.\n' "$actual_docker_arch" "$expected_docker_arch" >&2
  exit 1
}
network=chinesethings-ci-$arch
database=chinesethings-ci-db-$arch
wordpress=chinesethings-ci-wp-$arch
suffix=$arch

docker rm --force "$wordpress" "$database" >/dev/null 2>&1 || true
docker network rm "$network" >/dev/null 2>&1 || true
docker network create "$network" >/dev/null
cleanup() {
  docker rm --force "$wordpress" "$database" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
}
trap cleanup EXIT

db_password=$(openssl rand -hex 24)
root_password=$(openssl rand -hex 24)
admin_password=$(openssl rand -hex 24)
db_name="ci_fixture_$suffix"
db_user="ci_fixture_user_$suffix"
site_url="http://localhost"

# Use a pinned, architecture-compatible database image for the local fixture.
docker run --detach --network "$network" --network-alias ci-db --name "$database" \
  --env MARIADB_DATABASE="$db_name" \
  --env MARIADB_USER="$db_user" \
  --env MARIADB_PASSWORD="$db_password" \
  --env MARIADB_ROOT_PASSWORD="$root_password" \
  mariadb@sha256:a8992b5e5404d11e03c54a31d0c1bdea3fd116d283aa6d1a627551f29045309b >/dev/null

for attempt in $(seq 1 90); do
  if docker exec "$database" mariadb --host=ci-db --database="$db_name" --user="$db_user" --password="$db_password" --batch --skip-column-names --execute 'SELECT 1' >/dev/null 2>&1; then
    break
  fi
  if [[ "$attempt" == 90 ]]; then
    echo "Synthetic MariaDB did not become ready" >&2
    docker logs "$database" >&2
    exit 1
  fi
  sleep 2
done

# Prove replay is idempotent: the same synthetic key is applied twice and
# still yields exactly one row, then the fixture table is removed.
marker="synthetic-$suffix-$(openssl rand -hex 16)"
for attempt in 1 2; do
  docker exec "$database" mariadb --host=ci-db --database="$db_name" --user="$db_user" --password="$db_password" \
    --execute "CREATE TABLE IF NOT EXISTS ci_synthetic_fixture (id INT PRIMARY KEY, marker VARCHAR(80) NOT NULL); INSERT INTO ci_synthetic_fixture VALUES (1, '$marker') ON DUPLICATE KEY UPDATE marker=VALUES(marker);" >/dev/null
done
actual=$(docker exec "$database" mariadb --host=ci-db --database="$db_name" --user="$db_user" --password="$db_password" \
  --batch --skip-column-names --execute "SELECT CONCAT(COUNT(*), ':', MAX(marker)) FROM ci_synthetic_fixture WHERE id = 1;")
[[ "$actual" == "1:$marker" ]]

docker exec "$database" mariadb --host=ci-db --database="$db_name" --user="$db_user" --password="$db_password" \
  --execute 'DROP TABLE ci_synthetic_fixture' >/dev/null

start_wordpress() {
  local publish_port=${1:-}
  local -a publish_args=(--publish 127.0.0.1::80)
  if [[ -n "$publish_port" ]]; then
    publish_args=(--publish "127.0.0.1:$publish_port:80")
  fi
  docker run --detach --network "$network" "${publish_args[@]}" --name "$wordpress" \
    --env WORDPRESS_DB_HOST=ci-db:3306 \
    --env WORDPRESS_DB_NAME="$db_name" \
    --env WORDPRESS_DB_USER="$db_user" \
    --env WORDPRESS_DB_PASSWORD="$db_password" \
    --env WORDPRESS_SITE_URL="$site_url" \
    --env WORDPRESS_ADMIN_USER="ci_admin_$suffix" \
    --env WORDPRESS_ADMIN_PASSWORD="$admin_password" \
    --env WORDPRESS_ADMIN_EMAIL="ci-admin@example.invalid" \
    "$image" >/dev/null
}

start_wordpress
theme_ready=false
for attempt in $(seq 1 30); do
  if docker exec "$wordpress" /usr/local/bin/sync-chinesethings-theme >/dev/null 2>&1; then
    theme_ready=true
    break
  fi
  sleep 1
done
if [[ "$theme_ready" != true ]]; then
  echo 'Synthetic WordPress theme installation failed' >&2
  docker logs "$wordpress" >&2
  exit 1
fi

port=$(docker port "$wordpress" 80/tcp | awk -F: 'NR == 1 { print $NF }')
[[ "$port" =~ ^[0-9]+$ ]]
# Wait for the real Apache/PHP entrypoint bootstrap and theme activation.
ready=false
for attempt in $(seq 1 90); do
  if docker exec "$wordpress" php /usr/local/bin/bootstrap-chinesethings-wordpress.php --check >/dev/null 2>&1; then
    ready=true
    break
  fi
  if [[ "$attempt" == 90 ]]; then
    echo "Synthetic WordPress bootstrap did not become ready" >&2
    docker logs "$wordpress" >&2
    exit 1
  fi
  sleep 2
done
[[ "$ready" == true ]]
# The fixture's initial URL is intentionally synthetic. Update it to the locally
# published port so the homepage can be requested without redirects off-host.
docker exec "$database" mariadb --host=ci-db --database="$db_name" --user="$db_user" --password="$db_password" --execute "UPDATE wp_options SET option_value='http://127.0.0.1:$port' WHERE option_name IN ('siteurl', 'home');"
response=$(curl --fail --silent --show-error --max-time 10 "http://127.0.0.1:$port/")
[[ "$response" == *"A more thoughtful home, made simple."* ]]
[[ "$response" == *"scene-living.svg"* ]]
[[ "$response" == *"chinesethings-smart-home"* ]]

printf 'PASS: %s image started MariaDB, created synthetic WordPress data, activated the theme, and served the homepage (HTTP %s).\n' "$arch" "$(curl --silent --output /dev/null --write-out '%{http_code}' "http://127.0.0.1:$port/")"

# Exercise a failed synthetic revision and recover the previously healthy image
# on the exact same loopback-only port and database.
docker rm --force "$wordpress" >/dev/null
docker run --detach --network "$network" --publish "127.0.0.1:$port:80" --name "$wordpress" \
  --entrypoint /bin/sh "$image" -c 'exit 42' >/dev/null
[[ "$(docker wait "$wordpress")" == 42 ]]
if curl --fail --silent --max-time 3 "http://127.0.0.1:$port/" >/dev/null 2>&1; then
  echo 'Expected synthetic failed revision to be unavailable before rollback' >&2
  exit 1
fi
docker rm --force "$wordpress" >/dev/null
start_wordpress "$port"
theme_ready=false
for attempt in $(seq 1 30); do
  if docker exec "$wordpress" /usr/local/bin/sync-chinesethings-theme >/dev/null 2>&1; then
    theme_ready=true
    break
  fi
  sleep 1
done
if [[ "$theme_ready" != true ]]; then
  echo 'Synthetic rollback could not restore the ChineseThings theme' >&2
  docker logs "$wordpress" >&2
  exit 1
fi
ready=false
for attempt in $(seq 1 90); do
  if docker exec "$wordpress" php /usr/local/bin/bootstrap-chinesethings-wordpress.php --check >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 2
done
[[ "$ready" == true ]]
response=$(curl --fail --silent --show-error --max-time 10 "http://127.0.0.1:$port/")
[[ "$response" == *"A more thoughtful home, made simple."* ]]
[[ "$response" == *"scene-living.svg"* ]]
printf 'PASS: %s synthetic SQL replay was idempotent and failed revision rolled back to the known-good image.\n' "$arch"
