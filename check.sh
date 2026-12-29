#!/usr/bin/env bash
# Proves four things, and says PASS or FAIL for each:
#   1. the Compose projects are kept apart: a service can reach its own
#      Compose project, not another
#   2. a service can be created, used and removed, leaving nothing behind
#   3. the backup: the NAS pulls, this server only reads
#   4. the status page: on its one address, out of reach of the Compose
#      projects, and a job's report reaches it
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
docker compose -f compose-projects/sandbox/compose.yml up -d job >/dev/null 2>&1 || bad "start the test job in sandbox"
mkdir -p /srv/data/infrastructure/status
docker compose -f compose-projects/infrastructure/compose.yml up -d status >/dev/null 2>&1 || bad "start the status page"
sleep 2

echo "--- 1. Compose projects kept apart"
[ "$(docker compose ls -a -q | sort | tr '\n' ' ')" = "infrastructure personal sandbox work " ] && ok "Docker lists four Compose projects: infrastructure, personal, sandbox, work" || bad "Docker lists four Compose projects: infrastructure, personal, sandbox, work (it lists: $(docker compose ls -a -q | sort | tr '\n' ' '))"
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

echo "--- 4. The status page"
. /etc/vgt-1/status.env 2>/dev/null
sip=$(addr infrastructure-status-1)
for i in 1 2 3 4 5 6 7 8 9 10; do curl -fsS -m 3 "http://$sip:8080/health" >/dev/null 2>&1 && break; sleep 2; done
# shown <group> <name>: true or false, as the status page last has it
shown() { curl -fsS -m 5 "http://$sip:8080/api/v1/endpoints/statuses" 2>/dev/null | python3 -c "
import json,sys
for e in json.load(sys.stdin):
    if e.get('group')=='$1' and e.get('name')=='$2' and e.get('results'): print(str(e['results'][-1]['success']).lower())
" 2>/dev/null; }
curl -fsS -m 5 "http://${STATUS_ADDRESS:-none}:8100/health" 2>/dev/null | grep -q UP && ok "the status page answers on its one address ($STATUS_ADDRESS, port 8100)" || bad "the status page answers on its one address (${STATUS_ADDRESS:-not set}, port 8100)"
[ "$(ss -ltnH | awk '{print $4}' | grep ':8100$' | sort -u | tr '\n' ' ')" = "$STATUS_ADDRESS:8100 " ] && ok "the status page is open on that address and no other" || bad "the status page is open on that address and no other (open on: $(ss -ltnH | awk '{print $4}' | grep ':8100$' | tr '\n' ' '))"
for p in personal work sandbox; do
  if [ -z "$sip" ] || [ -n "$(get $p-net http://$sip:8080/health)" ]; then bad "$p cannot reach the status page"; else ok "$p cannot reach the status page"; fi
done
systemctl is-active -q status-collect.timer && ok "results are passed to the status page every minute" || bad "results are passed to the status page every minute"
R=/srv/data/sandbox/job/report; mkdir -p $R
docker pause sandbox-job-1 >/dev/null 2>&1
printf 'failed\nThe acceptance test wrote this\n' > $R/test-job; /usr/local/sbin/status-collect all >/dev/null 2>&1; sleep 1
[ "$(shown sandbox test-job)" = false ] && ok "a job's report that it failed shows as failed" || bad "a job's report that it failed shows as failed"
sleep 1; printf 'ok\nThe acceptance test wrote this\n' > $R/test-job; /usr/local/sbin/status-collect >/dev/null 2>&1; sleep 12   # the page holds its last answer for ten seconds
[ "$(shown sandbox test-job)" = true ] && ok "a job's report that it ran shows as ran" || bad "a job's report that it ran shows as ran"
docker unpause sandbox-job-1 >/dev/null 2>&1
[ "$(shown server disk-space)" = true ] && ok "the server's disk space is on the status page" || bad "the server's disk space is on the status page"
[ "$(shown server internet)" = true ] && ok "the status page sees the internet connection" || bad "the status page sees the internet connection"
docker inspect -f '{{json .HostConfig.ExtraHosts}}' infrastructure-status-1 2>/dev/null | grep -q host && bad "the status page is not pointed at the server itself" || ok "the status page is not pointed at the server itself"
[ -n "$(shown server nightly-backup)" ] && ok "the nightly backup's check is on the status page" || bad "the nightly backup's check is on the status page"
a=$(cat /srv/data/infrastructure/status/alive 2>/dev/null || echo 0)
[ $(( $(date +%s) - a )) -lt 120 ] && ok "the time stamp the NAS reads is fresh" || bad "the time stamp the NAS reads is fresh"
echo
[ $fails = 0 ] && echo "ALL PASSED" || echo "$fails FAILED"
exit $fails
