#!/usr/bin/env bash
# Passes results to the status page. Run every minute by the server itself
# (host/playbook.yml installs it as /usr/local/sbin/status-collect).
#
# 1. Reports from jobs. A job writes a file in its own data folder:
#      /srv/data/<Compose project>/<service>/report/<name>
#    First line: ok or failed. The lines after say what it ran on.
#    Each new report is passed on once. A job needs no network for this and
#    nothing in a Compose project can reach the status page.
# 2. The server's own checks, every ten minutes: disk space, the nightly backup.
# 3. A time stamp the NAS reads, to notice if this server goes quiet
#    (nas/watch.sh).
#
#   status-collect          what the timer runs
#   status-collect all      run the server's own checks now as well
set -uo pipefail
. /etc/vgt-1/status.env
STATE=/var/lib/status-collect
ALIVE=/srv/data/infrastructure/status/alive
mkdir -p "$STATE"

ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' infrastructure-status-1 2>/dev/null)
[ -n "$ip" ] || { echo "The status page is not running"; exit 1; }
curl -fsS -m 10 "http://$ip:8080/health" >/dev/null || { echo "The status page does not answer"; exit 1; }

# push <group> <name> <true|false> <what to show if it failed>
push() {
  curl -fsS -m 10 -o /dev/null -X POST -G \
    -H "Authorization: Bearer $STATUS_TOKEN" \
    --data-urlencode "success=$3" --data-urlencode "error=$4" \
    "http://$ip:8080/api/v1/endpoints/$1_$2/external"
}

# 1. Reports from jobs
for f in /srv/data/*/*/report/*; do
  [ -f "$f" ] || continue
  name=$(basename "$f"); group=$(echo "$f" | cut -d/ -f4)
  [[ "$name" =~ ^[a-z0-9][a-z0-9-]*$ ]] || continue
  seen=$(stat -c %Y "$f"); mark="$STATE/${group}_$name"
  [ "$(cat "$mark" 2>/dev/null)" = "$seen" ] && continue
  if [ "$(head -1 "$f")" = ok ]; then ok=true; said=""; else ok=false; said=$(head -4 "$f" | tr '\n' ' ' | cut -c1-200); fi
  push "$group" "$name" "$ok" "$said" && echo "$seen" > "$mark" || echo "Not on the status page's list: $group / $name ($f)"
done

# 2. The server's own checks
if [ "${1:-}" = all ] || [ "$(( 10#$(date +%M) % 10 ))" = 0 ]; then
  used=$(df --output=pcent / | tail -1 | tr -dc 0-9)
  if [ "$used" -lt 90 ]; then push server disk-space true ""; else push server disk-space false "The disk is $used percent full"; fi

  new=$(timeout 30 ls -1d /mnt/nas/serverbackup/vgt-1/copies/20* 2>/dev/null | tail -1)
  if [ -z "$new" ]; then
    push server nightly-backup false "The NAS's copies cannot be read from this server"
  elif [ "$(basename "$new" | cut -c1-10)" \> "$(date -d '2 days ago' +%F)" ]; then
    push server nightly-backup true ""
  else
    push server nightly-backup false "The newest copy is $(basename "$new")"
  fi
fi

# 3. Still here
date +%s > "$ALIVE"
