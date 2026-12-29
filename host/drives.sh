#!/usr/bin/env bash
# Opens the drives plugged into this server, read-only, at /mnt/drives/<name>.
#   sudo drives open     open every USB drive that is plugged in
#   sudo drives close    let go of them, so a drive can be pulled
#   drives list          what is open, with each volume's identity
# A drive's name comes from /etc/vgt-1/drives.names, which apply.sh writes
# from host/playbook.yml (drive_names). A drive not named there opens as
# unnamed-<the first eight characters of its volume's identity>.
# Nothing here can write to a drive: the drive is set read-only, it is read
# through a read-only loop device, and its volumes are opened read-only.
# Some old drives were formatted in a case that counted in 4096-byte blocks.
# Read the usual way they show no volume, so each drive is tried the usual
# way first and then that way. README.md, "Drives".
set -uo pipefail
BASE=/mnt/drives
NAMES=/etc/vgt-1/drives.names
KINDS=' hfsplus exfat ntfs vfat ext4 ext3 ext2 '
EFI=c12a7328-f81f-11d2-ba4b-00a0c93ec93b
act=${1:-list}

list() {
  lsblk -rn -o MOUNTPOINT,FSTYPE,SIZE,UUID,LABEL | awk -v b=$BASE/ 'index($1,b)==1 {print substr($1,length(b)+1), $2, $3, $4, $5}' | column -t
}
if [ "$act" = list ]; then list; exit 0; fi
[ "$(id -u)" = 0 ] || { echo "Run with sudo: sudo drives $act"; exit 1; }

disks() {
  lsblk -dn -o NAME,TRAN | awk '$2=="usb" {print "/dev/" $1}'
  for f in ${DRIVES_EXTRA:-}; do [ -e "$f" ] && echo "$f"; done
}
name_for() {
  local n; n=$(awk -v id="$1" '$1==id {print $2}' $NAMES 2>/dev/null | head -1)
  if [ -n "$n" ]; then echo "$n"; else echo "unnamed-$(echo "$1" | tr -d - | cut -c1-8)"; fi
}
# volumes <loop device>: one line for each volume: device kind identity
volumes() {
  lsblk -rn -o NAME,FSTYPE,UUID,PARTTYPE "$1" | awk -v efi=$EFI '$2!="" && $3!="" && $4!=efi {print "/dev/" $1, $2, $3}'
}
readable() {
  volumes "$1" | awk -v k="$KINDS" 'index(k, " " $2 " ")>0' | grep -q .
}
open_disk() {
  local disk=$1 loop= how dev kind id name where
  if [ -n "$(losetup -j "$disk")" ]; then
    loop=$(losetup -j "$disk" | head -1 | cut -d: -f1)
  else
    [ -b "$disk" ] && blockdev --setro "$disk"
    for how in usual 4096; do
      if [ $how = usual ]; then loop=$(losetup -f --show -r -P "$disk" 2>/dev/null)
      else loop=$(losetup -f --show -r -P -b 4096 "$disk" 2>/dev/null); fi
      [ -n "$loop" ] || continue
      udevadm settle; sleep 1
      readable "$loop" && break
      losetup -d "$loop"; loop=
    done
  fi
  [ -n "$loop" ] || { echo "$disk: no volume this server can read"; return; }
  while read -r dev kind id; do
    case "$KINDS" in *" $kind "*) ;; *) echo "$disk: a $kind volume, not opened"; continue;; esac
    name=$(name_for "$id"); where=$BASE/$name
    if findmnt -rn "$where" >/dev/null; then echo "$name: already open"; continue; fi
    mkdir -p "$where"
    if mount -o ro,nosuid,nodev,noexec "$dev" "$where" 2>/dev/null; then echo "$name: open, read-only ($kind, from $disk)"
    else rmdir "$where" 2>/dev/null; echo "$name: could not be opened ($kind, from $disk)"; fi
  done < <(volumes "$loop")
}
close_all() {
  local t l d
  while read -r t; do
    if umount "$t" 2>/dev/null; then rmdir "$t" 2>/dev/null; echo "${t#$BASE/}: closed"; else echo "${t#$BASE/}: in use, not closed"; fi
  done < <(findmnt -rn -o TARGET | awk -v b=$BASE/ 'index($1,b)==1')
  for d in $(disks); do
    for l in $(losetup -j "$d" | cut -d: -f1); do losetup -d "$l" 2>/dev/null; done
  done
}
mkdir -p $BASE
case "$act" in
  open)  n=0; for d in $(disks); do open_disk "$d"; n=$((n+1)); done; [ $n = 0 ] && echo "No drive is plugged in"; exit 0 ;;
  close) close_all; exit 0 ;;
  *) echo "Usage: sudo drives open | sudo drives close | drives list"; exit 1 ;;
esac
