#!/usr/bin/env bash
# A Compose project is a type of work: personal, work, sandbox or photos. Each has its
# own private network and its own services, kept apart from the others.
# One more, infrastructure, holds what several use cases need and none owns.
# A service is one folder inside it:
#   compose-projects/<Compose project>/<service>/compose.yml
# In that file the service has the same name as its folder.
#   ./service.sh new|up|down|remove <Compose project> <service> [--data]
set -euo pipefail
cd "$(dirname "$0")"
act="${1:-}"; proj="${2:-}"; svc="${3:-}"; opt="${4:-}"
usage="Usage: ./service.sh new|up|down|remove <Compose project> <service> [--data]"
case "$proj" in personal|work|sandbox|photos|infrastructure) ;; *) echo "The Compose project must be personal, work, sandbox, photos or infrastructure"; echo "$usage"; exit 1;; esac
dir="compose-projects/$proj"; file="$dir/compose.yml"
docker_() { if docker info >/dev/null 2>&1; then docker "$@"; else sudo docker "$@"; fi; }

# Writes the Compose project's own file from the service folders beside it,
# so the list of services is never typed.
join() {
  local f found=0
  { echo "# The $proj Compose project: every service folder beside this file, joined into one."
    echo "# Written by service.sh. Do not edit by hand."
    echo "name: $proj"
    for f in "$dir"/*/compose.yml; do
      [ -e "$f" ] || continue
      [ $found = 0 ] && echo "include:"
      found=1
      echo "  - $(basename "$(dirname "$f")")/compose.yml"
    done
    [ $found = 0 ] && echo "services: {}"
    echo "networks:"
    echo "  default:"
    echo "    name: $proj-net"
    echo "    external: true"
  } > "$file"
}

if [ "$act" = join ]; then join; echo "Wrote $file"; exit 0; fi
[[ "$svc" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "Service name: lower case letters, digits and dashes"; echo "$usage"; exit 1; }
sdir="$dir/$svc"; data="/srv/data/$proj/$svc"

case "$act" in
  new)
    [ -e "$sdir" ] && { echo "$sdir already exists"; exit 1; }
    mkdir -p "$sdir" "$data"
    cat > "$sdir/compose.yml" <<TEMPLATE
# Made from the template: serves one page from its data folder. Change it to what this service is.
services:
  $svc:
    image: busybox:stable
    command: httpd -f -p 8080 -h /data
    volumes:
      - $data:/data
    restart: unless-stopped
TEMPLATE
    join
    echo "Made $sdir and $data. Edit $sdir/compose.yml, then: ./service.sh up $proj $svc" ;;
  up)
    [ -e "$sdir/compose.yml" ] || { echo "No such service: $sdir"; exit 1; }
    mkdir -p "$data"; join
    docker_ compose -f "$file" up -d "$svc" ;;
  down)
    docker_ compose -f "$file" rm -sf "$svc" ;;
  remove)
    [ -e "$sdir/compose.yml" ] && docker_ compose -f "$file" rm -sf "$svc"
    rm -rf "$sdir"; join; echo "Removed $sdir"
    if [ "$opt" = "--data" ]; then sudo rm -rf "$data"; echo "Removed $data"; else echo "Data kept at $data"; fi ;;
  *) echo "$usage"; exit 1 ;;
esac
