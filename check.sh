#!/usr/bin/env bash
# Proves seven things, and says PASS or FAIL for each:
#   1. the Compose projects are kept apart: a service can reach its own
#      Compose project, not another
#   2. a service can be created, used and removed, leaving nothing behind
#   3. the backup: the NAS pulls, this server only reads
#   4. the status page: out of reach of the Compose projects, and a job's
#      report reaches it
#   5. the web server: the one way in, on one address, and Docker publishes
#      nothing anywhere else
#   6. drives: opened by one command, read-only, and only a service given
#      one can see it
#   7. de-dupe: its command is in place, it has no network, and the earlier
#      scans are in its catalogue whole; its view is given the pages to read
#      and one file to write presses in; a press that is not on the page, or
#      comes from another site, is refused; and only the run a press starts
#      has the inbox for writing
# Run: sudo ./check.sh
set -uo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run with sudo: sudo ./check.sh"; exit 1; }
fails=0
ok()  { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; fails=$((fails+1)); }
get() { docker run --rm --network "$1" busybox:stable wget -qO- -T 4 "$2" 2>/dev/null; }
# The Compose projects for work. infrastructure is apart from all of them.
WORK="personal work sandbox photos"
addr() { docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$1" 2>/dev/null; }

for p in $WORK; do
  mkdir -p /srv/data/$p/hello; echo "hello from $p" > /srv/data/$p/hello/index.html
  docker compose -f compose-projects/$p/compose.yml up -d hello >/dev/null 2>&1 || bad "start the test service in $p"
done
docker compose -f compose-projects/sandbox/compose.yml up -d job >/dev/null 2>&1 || bad "start the test job in sandbox"
mkdir -p /srv/data/infrastructure/status
docker compose -f compose-projects/infrastructure/compose.yml up -d status >/dev/null 2>&1 || bad "start the status page"
sleep 2

echo "--- 1. Compose projects kept apart"
[ "$(docker compose ls -a -q | sort | tr '\n' ' ')" = "infrastructure personal photos sandbox work " ] && ok "Docker lists five Compose projects: infrastructure, personal, photos, sandbox, work" || bad "Docker lists five Compose projects: infrastructure, personal, photos, sandbox, work (it lists: $(docker compose ls -a -q | sort | tr '\n' ' '))"
for p in $WORK; do
  [ "$(get $p-net http://hello:8080)" = "hello from $p" ] && ok "inside $p, its service answers" || bad "inside $p, its service answers"
done
for from in $WORK; do for to in $WORK; do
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
  # The NAS connector: a service is given a NAS folder by one line.
  seen=$(docker run --rm -v /mnt/nas/serverbackup:/nas/serverbackup:ro busybox:stable ls /nas/serverbackup/vgt-1 2>/dev/null)
  [ -n "$seen" ] && ok "a service given a NAS folder can read it" || bad "a service given a NAS folder can read it"
  docker run --rm -v /mnt/nas/serverbackup:/nas/serverbackup:ro busybox:stable touch /nas/serverbackup/vgt-1/write-test 2>/dev/null
  [ -e "$B/write-test" ] && bad "a service given a NAS folder cannot write to it" || ok "a service given a NAS folder cannot write to it"
  [ -z "$(docker run --rm busybox:stable ls /nas /mnt/nas 2>/dev/null)" ] && ok "a service not given a NAS folder cannot see it" || bad "a service not given a NAS folder cannot see it"
fi

# The Photos folder and the inbox (docs/de-dupe.md).
P=/mnt/nas/photos
if ! timeout 30 ls $P >/dev/null 2>&1; then
  echo "SKIP  the Photos folder cannot be read from here (no NAS, or its rule is not set)"
else
  [ -n "$(docker run --rm -v $P:/nas/photos:ro busybox:stable ls /nas/photos 2>/dev/null | head -1)" ] && ok "a service given the Photos folder can read it" || bad "a service given the Photos folder can read it"
  docker run --rm -v $P:/nas/photos:ro busybox:stable touch /nas/photos/write-test 2>/dev/null; touch $P/write-test 2>/dev/null
  [ -e $P/write-test ] && bad "nothing on this server can write to the Photos folder" || ok "nothing on this server can write to the Photos folder"
  rm -f $P/write-test 2>/dev/null
fi
I=/mnt/naswrite/photosinbox
if ! timeout 30 ls $I >/dev/null 2>&1; then
  echo "SKIP  the inbox cannot be reached from here (no NAS, or its rule is not set)"
else
  t=$I/.acceptance-test-$$
  touch $t 2>/dev/null; [ -e $t ] && ok "the Operator can write to the inbox" || bad "the Operator can write to the inbox"
  rm -f $t 2>/dev/null; [ -e $t ] && bad "the test file is gone from the inbox" || ok "the test file is gone from the inbox"
  runuser -u nobody -- ls $I >/dev/null 2>&1 && bad "the inbox is out of reach without sudo" || ok "the inbox is out of reach without sudo"
  docker run --rm -v $I:/nas/inbox:ro busybox:stable touch /nas/inbox/write-test 2>/dev/null
  [ -e $I/write-test ] && bad "a service given the inbox cannot write to it" || ok "a service given the inbox cannot write to it"
  rm -f $I/write-test 2>/dev/null
fi
rw=$(findmnt -t nfs,nfs4 -n -o TARGET,OPTIONS 2>/dev/null | awk '$2 ~ /(^|,)rw(,|$)/ && $1 !~ /^\/mnt\/naswrite\// {print $1}' | tr '\n' ' ')
[ -z "$rw" ] && ok "no NAS folder but the inbox is linked for writing" || bad "no NAS folder but the inbox is linked for writing (found: $rw)"

echo "--- 4. The status page"
. /etc/vgt-1/status.env 2>/dev/null
. /etc/vgt-1/web.env 2>/dev/null
sip=$(addr infrastructure-status-1)
for i in 1 2 3 4 5 6 7 8 9 10; do curl -fsS -m 3 "http://$sip:8080/health" >/dev/null 2>&1 && break; sleep 2; done
# shown <group> <name>: true or false, as the status page last has it
shown() { curl -fsS -m 5 "http://$sip:8080/api/v1/endpoints/statuses" 2>/dev/null | python3 -c "
import json,sys
for e in json.load(sys.stdin):
    if e.get('group')=='$1' and e.get('name')=='$2' and e.get('results'): print(str(e['results'][-1]['success']).lower())
" 2>/dev/null; }
for p in $WORK; do
  if [ -z "$sip" ] || [ -n "$(get $p-net http://$sip:8080/health)" ]; then bad "$p cannot reach the status page"; else ok "$p cannot reach the status page"; fi
done
systemctl is-active -q status-collect.timer && ok "results are passed to the status page every minute" || bad "results are passed to the status page every minute"
R=/srv/data/sandbox/job/report; mkdir -p $R
docker pause sandbox-job-1 >/dev/null 2>&1
printf 'failed\nThe acceptance test wrote this\n' > $R/test-job; /usr/local/sbin/status-collect all >/dev/null 2>&1
sleep 12   # the page holds its last answer for ten seconds, longer than that if it is open in a browser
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

echo "--- 5. The web server"
W=${WEB_ADDRESS:-none}
curl -fsS -m 5 "http://$W/" 2>/dev/null | grep "Home server" >/dev/null && ok "the front page answers on the web server's one address ($W)" || bad "the front page answers on the web server's one address ($W)"
curl -fsS -m 5 "http://$W:8100/health" 2>/dev/null | grep UP >/dev/null && ok "the status page answers through the web server (port 8100)" || bad "the status page answers through the web server (port 8100)"
curl -s -m 5 -o /dev/null -w '%{redirect_url}' "http://$W/status" 2>/dev/null | grep -q ":8100/" && ok "the path /status leads to the status page" || bad "the path /status leads to the status page"
open=$(ss -ltnpH | grep caddy | awk '{print $4}' | grep -v '^127\.0\.0\.1:2019$' | sort -u | tr '\n' ' ')
[ "$open" = "$W:80 $W:8100 " ] && ok "the web server is open on that address and no other" || bad "the web server is open on that address and no other (open on: $open)"
pub=$(docker ps --format '{{.Ports}}' | tr ',' '\n' | grep -- '->' | grep -v '^ *127\.0\.0\.1:' | tr '\n' ' ')
[ -z "$pub" ] && ok "Docker publishes on this machine only" || bad "Docker publishes on this machine only (found: $pub)"
for p in $WORK infrastructure; do
  [ -z "$(get $p-net http://$W/)" ] && ok "$p cannot reach the web server" || bad "$p cannot reach the web server"
done
echo "--- 6. Drives"
[ -x /usr/local/sbin/drives ] && systemctl is-enabled -q drives-open.service 2>/dev/null && ok "drives are opened by one command, and again after a restart" || bad "drives are opened by one command, and again after a restart"
D=$(findmnt -rn -o TARGET | awk 'index($1,"/mnt/drives/")==1' | head -1)
if [ -z "$D" ]; then
  echo "SKIP  no drive is open (none plugged in, or sudo drives open has not been run)"
else
  n=${D#/mnt/drives/}
  notro=$(findmnt -rn -o TARGET,OPTIONS | awk 'index($1,"/mnt/drives/")==1 && $2 !~ /(^|,)ro(,|$)/ {print $1}' | tr '\n' ' ')
  [ -z "$notro" ] && ok "every open drive is read-only" || bad "every open drive is read-only (not: $notro)"
  touch $D/write-test 2>/dev/null; [ -e $D/write-test ] && bad "nothing on this server can write to a drive" || ok "nothing on this server can write to a drive"
  [ -n "$(docker run --rm -v $D:/drives/$n:ro busybox:stable ls /drives/$n 2>/dev/null | head -1)" ] && ok "a service given a drive can read it" || bad "a service given a drive can read it"
  docker run --rm -v $D:/drives/$n:ro busybox:stable touch /drives/$n/write-test 2>/dev/null
  [ -e $D/write-test ] && bad "a service given a drive cannot write to it" || ok "a service given a drive cannot write to it"
  [ -z "$(docker run --rm busybox:stable ls /drives /mnt/drives 2>/dev/null)" ] && ok "a service not given a drive cannot see it" || bad "a service not given a drive cannot see it"
fi
echo "--- 7. De-dupe"
[ -x /usr/local/sbin/dedupe ] && ok "the dedupe command is in place" || bad "the dedupe command is in place"
cfg=$(docker compose -f compose-projects/photos/compose.yml config 2>/dev/null)
[ -n "$cfg" ] && ok "the de-dupe service's settings are sound" || bad "the de-dupe service's settings are sound"
echo "$cfg" | grep -q 'network_mode: none' && ok "the de-dupe service has no network" || bad "the de-dupe service has no network"
if ! timeout 30 ls /mnt/nas/photos >/dev/null 2>&1 || ! timeout 30 ls /mnt/nas/dedupescans >/dev/null 2>&1; then
  echo "SKIP  the de-dupe service cannot run from here (no NAS, or its rule is not set)"
else
  st=$(/usr/local/sbin/dedupe status 2>/dev/null)
  echo "$st" | grep -q 'The earlier scans' && ok "the de-dupe service runs" || bad "the de-dupe service runs"
  if echo "$st" | grep -q 'none brought in yet'; then
    echo "SKIP  the earlier scans have not been brought in yet (sudo dedupe import)"
  else
    /usr/local/sbin/dedupe check-import >/dev/null 2>&1 && ok "the earlier scans are in the catalogue whole, row for row" || bad "the earlier scans are in the catalogue whole, row for row"
  fi
fi
# The view: one small service, given the pages to read and one file to write presses in.
V=photos-de-dupe-view-1
docker compose -f compose-projects/photos/compose.yml up -d de-dupe-view >/dev/null 2>&1
Q=/srv/data/photos/de-dupe/presses/requests
m=$(docker inspect -f '{{range .Mounts}}{{.Source}} {{.RW}}{{"\n"}}{{end}}' $V 2>/dev/null | grep . | sort | tr '\n' ';')
[ "$m" = "$PWD/compose-projects/photos/de-dupe-view/press.py false;/etc/localtime false;/srv/data/photos/de-dupe/page false;$Q true;" ] || [ "$m" = "/etc/localtime false;$PWD/compose-projects/photos/de-dupe-view/press.py false;/srv/data/photos/de-dupe/page false;$Q true;" ] && ok "the de-dupe view is given its pages, its own program and the clock to read, and one file to write presses in" || bad "the de-dupe view is given its pages, its own program and the clock to read, and one file to write presses in (it has: $m)"
[ -z "$(docker exec $V sh -c 'touch /page/x /app/x /presses/x /x /tmp/x 2>/dev/null; ls /page/x /app/x /presses/x /x /tmp/x 2>/dev/null')" ] && ok "the de-dupe view can write nowhere else" || bad "the de-dupe view can write nowhere else"
[ -z "$(docker exec $V ls /nas /drives /data 2>/dev/null)" ] && ok "the de-dupe view cannot see the photos, the drives or the catalogue" || bad "the de-dupe view cannot see the photos, the drives or the catalogue"
if [ ! -e /srv/data/photos/de-dupe/page/index.html ]; then
  echo "SKIP  the de-dupe pages have not been written yet (sudo dedupe view)"
else
  U="http://${WEB_ADDRESS:-none}/de-dupe"
  # The whole page is read before it is looked at: stopping at the first match cuts a large page off, and that reads as a failure (31 Dec 2026).
  curl -fsS -m 5 "$U/" 2>/dev/null | grep "De-dupe" >/dev/null && ok "the de-dupe view answers through the web server (/de-dupe/)" || bad "the de-dupe view answers through the web server (/de-dupe/)"
  before=$(stat -c %s $Q 2>/dev/null)
  r1=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -H "Origin: http://${WEB_ADDRESS:-none}" --data 'what=bring-in&folder=0000000000000000' "$U/press")
  r2=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -H "Origin: http://${WEB_ADDRESS:-none}" --data 'what=delete&folder=0000000000000000' "$U/press")
  r3=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -H "Origin: http://another.site.example" --data 'what=bring-in&folder=0000000000000000' "$U/press")
  r4=$(curl -s -m 5 -o /dev/null -w '%{http_code}' --data 'what=bring-in&folder=0000000000000000' "$U/press")
  [ "$r1 $r2" = "400 400" ] && ok "a press for something not on the page is refused" || bad "a press for something not on the page is refused (answers: $r1 $r2)"
  [ "$r3 $r4" = "403 403" ] && ok "a press that does not come from the page itself is refused" || bad "a press that does not come from the page itself is refused (answers: $r3 $r4)"
  [ -n "$before" ] && [ "$before" = "$(stat -c %s $Q 2>/dev/null)" ] && ok "a refused press writes nothing down" || bad "a refused press writes nothing down"
fi
# The inbox for writing: only the run a press starts.
systemctl is-enabled -q dedupe-press.path 2>/dev/null && systemctl is-active -q dedupe-press.path 2>/dev/null && ok "a press written down starts the run that acts on it" || bad "a press written down starts the run that acts on it"
w=$(for p in $WORK infrastructure; do docker compose -f compose-projects/$p/compose.yml config --format json 2>/dev/null | python3 -c "
import json,sys
for name,s in sorted(json.load(sys.stdin).get('services',{}).items()):
    for v in s.get('volumes',[]):
        if str(v.get('source','')).startswith('/mnt/nas') and not v.get('read_only'): print('$p/'+name+':'+v['source'])
" 2>/dev/null; done | tr '\n' ' ')
[ "$w" = "photos/de-dupe-bring-in:/mnt/naswrite/photosinbox " ] && ok "one service is given the NAS for writing: de-dupe-bring-in, and only the inbox" || bad "one service is given the NAS for writing: de-dupe-bring-in, and only the inbox (found: $w)"
r=$(for id in $(docker ps -q); do docker inspect -f '{{.Name}} {{range .Mounts}}{{if .RW}}{{.Source}} {{end}}{{end}}' $id; done 2>/dev/null | awk '/\/mnt\/nas/ && $1 != "/de-dupe-act" {print $1}' | tr '\n' ' ')
[ -z "$r" ] && ok "nothing left running has the NAS for writing" || bad "nothing left running has the NAS for writing (found: $r)"
grep -q -E 'os\.(remove|unlink|rmdir|removedirs)|shutil\.|rmtree' compose-projects/photos/de-dupe-bring-in/bring.py && bad "the program that brings in has nothing in it that deletes" || ok "the program that brings in has nothing in it that deletes"
echo
[ $fails = 0 ] && echo "ALL PASSED" || echo "$fails FAILED"
exit $fails
