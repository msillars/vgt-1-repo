#!/usr/bin/env bash
# One service is one folder: areas/<area>/<service>/compose.yml
#   ./service.sh new|up|down|remove <area> <service> [--data]
set -euo pipefail
cd "$(dirname "$0")"
act="${1:-}"; area="${2:-}"; svc="${3:-}"; opt="${4:-}"
case "$area" in personal|work|sandbox) ;; *) echo "Area must be personal, work or sandbox"; exit 1;; esac
[[ "$svc" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "Service name: lower case letters, digits and dashes"; exit 1; }
dir="areas/$area/$svc"; data="/srv/data/$area/$svc"
docker_() { if docker info >/dev/null 2>&1; then docker "$@"; else sudo docker "$@"; fi; }
case "$act" in
  new)
    [ -e "$dir" ] && { echo "$dir already exists"; exit 1; }
    mkdir -p "$dir" "$data"
    sed -e "s/personal/$area/g" -e "s/-hello/-$svc/" -e "s#/hello:#/$svc:#" areas/personal/hello/compose.yml > "$dir/compose.yml"
    echo "Made $dir and $data. Edit $dir/compose.yml, then: ./service.sh up $area $svc" ;;
  up)     mkdir -p "$data"; docker_ compose -f "$dir/compose.yml" up -d ;;
  down)   docker_ compose -f "$dir/compose.yml" down ;;
  remove)
    docker_ compose -f "$dir/compose.yml" down --remove-orphans
    rm -rf "$dir"; echo "Removed $dir"
    if [ "$opt" = "--data" ]; then sudo rm -rf "$data"; echo "Removed $data"; else echo "Data kept at $data"; fi ;;
  *) echo "Usage: ./service.sh new|up|down|remove <area> <service> [--data]"; exit 1 ;;
esac
