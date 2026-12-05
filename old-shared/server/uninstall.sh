#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
conf=/etc/samba/smb.conf
backup=$(mktemp /etc/samba/smb.conf.old-shared.XXXXXX)
cp -p "$conf" "$backup"
trap 'cp -p "$backup" "$conf"' ERR
sed -i '/^# BEGIN OLD-SHARED$/,/^# END OLD-SHARED$/d' "$conf"
testparm -s >/dev/null
systemctl reload-or-restart smbd
trap - ERR
echo "Share removed; data untouched. Global guest mapping retained; review $backup."
