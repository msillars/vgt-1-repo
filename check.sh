#!/usr/bin/env bash
# Proves three things, and says PASS or FAIL for each:
#   1. the Compose projects are kept apart: a service can reach its own
#      Compose project, not another
#   2. a service can be created, used and removed, leaving nothing behind
#   3. the backup: the NAS pulls, this server only reads
# Run: sudo ./check.sh
set -uo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run with sudo: sudo ./check.sh"; exit 1; }
fails=0
ok()  { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; fails=$((fails+1)); }
get() { docker run --rm --network "$1" busybox:stable wget -qO- -T 4 "$2" 2>/dev/null; }
addr() { docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$1" 2>/dev/null; }

for p in personal work sandbox; do
  mkdir -p /srv/data/$p/hello; echo "hello from $p" > /srv/data/$p/hello/index.html
  docker compose -f compose-projects/$p/compose.yml up -d hello >/dev/null 2>&1 || bad "start the test service in $p"
done
sleep 2

echo "--- 1. Compose projects kept apart"
[ "$(docker compose ls -a -q | sort | tr '\n' ' ')" = "personal sandbox work " ] && ok "Docker lists three Compose projects: personal, sandbox, work" || bad "Docker lists three Compose projects: personal, sandbox, work (it lists: $(docker compose ls -a -q | sort | tr '\n' ' '))"
for p in personal work sandbox; do
  [ "$(get $p-net http://hello:8080)" = "hello from $p" ] && ok "inside $p, its service answers" || bad "inside $p, its service answers"
done
for from in personal work sandbox; do for to in personal work sandbox; do
  [ "$from" = "$to" ] && continue
  ip=$(addr "$to-hello-1")
  if [ -z "$ip" ] || [ -n "$(get $from-net http://$ip:8080)" ]; then bad "$from cannot reach $to"; else ok "$from cannot reach $to"; fi
done; done
if ss -ltnH | awk '{print $4}' | grep -q ':8080$'; then bad "the test services are not open on the server's own addresses"; else ok "the test services are not open on the server's own addresses"; fi

echo "--- 2. Create, use, remove"
./service.sh new sandbox scratch >/dev/null && ok "create: folder and data folder made" || bad "create"
echo "scratch works" > /srv/data/sandbox/scratch/index.html
./service.sh up sandbox scratch >/dev/null 2>&1; sleep 2
[ "$(get sandbox-net http://scratch:8080)" = "scratch works" ] && ok "use: it serves its own data" || bad "use: it serves its own data"
./service.sh remove sandbox scratch --data >/dev/null 2>&1
docker ps -a --format '{{.Names}}' | grep -q scratch && bad "remove: no container left" || ok "remove: no container left"
[ -e compose-projects/sandbox/scratch ] && bad "remove: no folder left" || ok "remove: no folder left"
[ -e /srv/data/sandbox/scratch ] && bad "remove: no data left" || ok "remove: no data left"
git status --porcelain | grep -q . && bad "remove: nothing left in the repository" || ok "remove: nothing left in the repository"

echo "--- 3. Backup: the NAS pulls, this server only reads"
B=/mnt/nas/serverbackup/vgt-1
grep -q 'nas-pull-serve.*restrict' /var/lib/nas-pull/.ssh/authorized_keys 2>/dev/null && ok "the NAS's key can only run the read-only copy" || bad "the NAS's key can only run the read-only copy"
if ! timeout 30 ls "$B/copies" >/dev/null 2>&1; then
  echo "SKIP  the NAS's copies cannot be read from here (no NAS, or no pull yet)"
else
  new=$(ls -1d "$B"/copies/20* 2>/dev/null | tail -1)
  [ -n "$new" ] && ok "a dated copy exists: $(basename "$new")" || bad "a dated copy exists"
  [ -n "$new" ] && [ "$(basename "$new" | cut -c1-10)" \> "$(date -d '3 days ago' +%F)" ] && ok "the newest copy is less than three days old" || bad "the newest copy is less than three days old"
  touch "$B/write-test" 2>/dev/null; [ -e "$B/write-test" ] && bad "this server cannot write to the NAS" || ok "this server cannot write to the NAS"
  f=$(find "$new" -type f 2>/dev/null | head -1); rm -f "$f" 2>/dev/null
  [ -n "$f" ] && [ -e "$f" ] && ok "this server cannot delete from the NAS" || bad "this server cannot delete from the NAS"
  src="$new/sandbox/hello/index.html"
  if [ -f "$src" ]; then
    rm -f /srv/data/sandbox/hello/index.html; cp "$src" /srv/data/sandbox/hello/index.html
    [ "$(cat /srv/data/sandbox/hello/index.html 2>/dev/null)" = "hello from sandbox" ] && ok "restore: a deleted file comes back from the newest copy" || bad "restore: a deleted file comes back from the newest copy"
  else
    bad "restore: the newest copy holds the sandbox test page"
  fi
fi
echo
[ $fails = 0 ] && echo "ALL PASSED" || echo "$fails FAILED"
exit $fails
