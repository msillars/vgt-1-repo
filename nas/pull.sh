#!/bin/sh
# Pulls the home server's data (vgt-1, /srv/data) into dated copies on this NAS.
# A copy of this script is kept with the server's setup: vgt-1-repo, nas/pull.sh
KEY=/root/.ssh/nas_pull
DEST=/volume1/ServerBackup/vgt-1
SERVER=192.168.20.5
mkdir -p /root/.ssh "$DEST/copies"
chmod 700 /root/.ssh
[ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -C "nas-pull@Photos" -f "$KEY"
cp "$KEY.pub" "$DEST/nas_pull.pub"
echo "$SERVER ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBPde/PP6Qlvmm+eyEgNXaWxPnjNXNdb1f5gCtv3wN2f" > /root/.ssh/nas_pull_known_hosts
NOW=$(date +%Y-%m-%d-%H%M)
LAST=$(ls -1d "$DEST"/copies/20* 2>/dev/null | tail -1)
rm -rf "$DEST/copies/.incoming"
rsync -a --numeric-ids ${LAST:+--link-dest="$LAST"} -e "ssh -i $KEY -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/root/.ssh/nas_pull_known_hosts" "nas-pull@$SERVER:/" "$DEST/copies/.incoming/" >> "$DEST/pull.log" 2>&1
RC=$?
if [ $RC -eq 0 ]; then
  mv "$DEST/copies/.incoming" "$DEST/copies/$NOW"
  echo "$(date '+%Y-%m-%d %H:%M') ok: $NOW" >> "$DEST/pull.log"
else
  rm -rf "$DEST/copies/.incoming"
  echo "$(date '+%Y-%m-%d %H:%M') FAILED, rsync code $RC" >> "$DEST/pull.log"
fi
exit $RC
