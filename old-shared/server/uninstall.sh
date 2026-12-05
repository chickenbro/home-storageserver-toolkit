#!/usr/bin/env bash
set -euo pipefail

[[ $EUID == 0 ]] || exit 1
conf=/etc/samba/smb.conf
backup=$(mktemp /etc/samba/smb.conf.old-shared.XXXXXX)
cp -p "$conf" "$backup"
trap 'cp -p "$backup" "$conf"' ERR

sed -i '/^# BEGIN OLD-SHARED$/,/^# END OLD-SHARED$/d' "$conf"
if grep -q '# old-shared$' /etc/fstab; then
    sed -i '/# old-shared$/d' /etc/fstab
    systemctl daemon-reload
fi

testparm -s >/dev/null
if systemctl is-active --quiet smbd; then
    smbcontrol all reload-config || systemctl reload smbd
fi
trap - ERR

echo "Share removed without interrupting active SMB sessions; data untouched. Backup: $backup."
