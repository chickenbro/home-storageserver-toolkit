#!/bin/bash
set -uo pipefail
fail=0
check() {
    local label=$1
    shift
    if "$@"; then echo "PASS $label"; else
        echo "FAIL $label"
        fail=1
    fi
}
check active-mount mountpoint -q /storage/projects
check archive-mount mountpoint -q /archive
check pool-health bash -c '[[ $(zpool list -H -o health storage) == ONLINE ]]'
check samba-config testparm -s
for u in smbd wg-quick@wg0 duckdns.timer sanoid.timer storage-backup.timer cockpit.socket storage-health.timer; do check "$u" systemctl is-active --quiet "$u"; done
check firewall nft list table inet storage_guard
check ddns-last-run bash -c '[[ $(systemctl show -p Result --value duckdns.service) == success ]]'
check backup-last-run bash -c '[[ $(systemctl show -p Result --value storage-backup.service) == success && $(systemctl show -p ExecMainExitTimestampMonotonic --value storage-backup.service) != 0 ]]'
check capacity bash -c 'zpool list -Hp -o capacity storage archive | awk '\''$1>=80 {bad=1} END {exit bad}'\'''
lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS
zpool status
wg show
systemctl --failed
exit "$fail"
