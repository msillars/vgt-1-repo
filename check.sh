#!/usr/bin/env bash
# Proves two things, and says PASS or FAIL for each:
#   1. the areas are kept apart: a service can reach its own area, not another
#   2. a service can be created, used and removed, leaving nothing behind
# Run: sudo ./check.sh
set -uo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run with sudo: sudo ./check.sh"; exit 1; }
fails=0
ok()  { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; fails=$((fails+1)); }
get() { docker run --rm --network "$1" busybox:stable wget -qO- -T 4 "$2" 2>/dev/null; }

for a in personal work sandbox; do
  mkdir -p /srv/data/$a/hello; echo "hello from $a" > /srv/data/$a/hello/index.html
  docker compose -f areas/$a/hello/compose.yml up -d >/dev/null 2>&1 || bad "start the test service in $a"
done
sleep 2

echo "--- 1. Areas kept apart"
for a in personal work sandbox; do
  [ "$(get area-$a http://hello:8080)" = "hello from $a" ] && ok "inside $a, its service answers" || bad "inside $a, its service answers"
done
for from in personal work sandbox; do for to in personal work sandbox; do
  [ "$from" = "$to" ] && continue
  ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$to-hello-hello-1")
  if [ -n "$(get area-$from http://$ip:8080)" ]; then bad "$from cannot reach $to"; else ok "$from cannot reach $to"; fi
done; done
if ss -ltnH | awk '{print $4}' | grep -q ':8080$'; then bad "the test services are not open on the server's own addresses"; else ok "the test services are not open on the server's own addresses"; fi

echo "--- 2. Create, use, remove"
./service.sh new sandbox scratch >/dev/null && ok "create: folder and data folder made" || bad "create"
echo "scratch works" > /srv/data/sandbox/scratch/index.html
./service.sh up sandbox scratch >/dev/null 2>&1; sleep 2
ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' sandbox-scratch-hello-1 2>/dev/null)
[ "$(get area-sandbox http://$ip:8080)" = "scratch works" ] && ok "use: it serves its own data" || bad "use: it serves its own data"
./service.sh remove sandbox scratch --data >/dev/null 2>&1
docker ps -a --format '{{.Names}}' | grep -q scratch && bad "remove: no container left" || ok "remove: no container left"
[ -e areas/sandbox/scratch ] && bad "remove: no folder left" || ok "remove: no folder left"
[ -e /srv/data/sandbox/scratch ] && bad "remove: no data left" || ok "remove: no data left"
git status --porcelain | grep -q scratch && bad "remove: nothing left in the repository" || ok "remove: nothing left in the repository"

echo
[ $fails = 0 ] && echo "ALL PASSED" || echo "$fails FAILED"
exit $fails
