#!/bin/sh
# Notices if the home server (vgt-1) goes quiet. Run on this NAS every 15
# minutes, as root, by a scheduled task set to email when it ends abnormally.
# A copy of this script is kept with the server's setup: vgt-1-repo, nas/watch.sh
#
# The server stamps the time every minute while its status page is running
# (/srv/data/infrastructure/status/alive). This reads that stamp through the
# login the nightly pull already uses, which can only read. If the stamp is
# older than ten minutes, or cannot be read, the server is down or its status
# page has stopped. It ends abnormally once, when that starts, so one email
# is sent and not one every 15 minutes.
KEY=/root/.ssh/nas_pull
DEST=/volume1/ServerBackup/vgt-1
SERVER=192.168.20.5
T=$(mktemp -d)
rsync -e "ssh -i $KEY -o BatchMode=yes -o ConnectTimeout=15 -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/root/.ssh/nas_pull_known_hosts" "nas-pull@$SERVER:/infrastructure/status/alive" "$T/alive" 2>/dev/null
SEEN=$(cat "$T/alive" 2>/dev/null); rm -rf "$T"
NOW=$(date +%s)
if [ -n "$SEEN" ] && [ $((NOW - SEEN)) -lt 600 ]; then IS=up; else IS=down; fi
WAS=$(cat "$DEST/watch.state" 2>/dev/null || echo up)
echo "$IS" > "$DEST/watch.state"
echo "$(date '+%Y-%m-%d %H:%M') $IS" >> "$DEST/watch.log"
if [ "$IS" = down ] && [ "$WAS" = up ]; then
  echo "The home server (vgt-1) has gone quiet: it is down, or its status page has stopped."
  exit 1
fi
exit 0
