#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo "Run with sudo"; exit 1; }
disk=/dev/sda1
user=${SHARE_USER:-naman}
lan=${LAN_CIDR:-192.168.1.0/24}
id "$user" >/dev/null
[[ -b "$disk" ]] || { echo "Disk missing"; exit 1; }
mp=$(findmnt -rn -S "$disk" -o TARGET | head -n1)
[[ -n "$mp" && "$mp" != / && "$mp" != /boot* ]] || { echo "Mount old disk first"; exit 1; }
[[ "$mp" != *$'\n'* && "$mp" != *'#'* && "$mp" != *';'* ]] || exit 1
runuser -u "$user" -- test -w "$mp" || { echo "Share user cannot write to $mp; fix mount permissions first"; exit 1; }
apt-get update
apt-get install -y samba
conf=/etc/samba/smb.conf
backup=$(mktemp /etc/samba/smb.conf.old-shared.XXXXXX)
cp -p "$conf" "$backup"
trap 'cp -p "$backup" "$conf"' ERR
sed -i '/^# BEGIN OLD-SHARED$/,/^# END OLD-SHARED$/d' "$conf"
if grep -Eiq '^\s*\[old-disk\]' "$conf"; then echo "Existing unmanaged share; abort"; cp -p "$backup" "$conf"; exit 1; fi
# Samba guest mapping is global; preserve existing settings unless explicitly needed.
if ! testparm -s --parameter-name='map to guest' 2>/dev/null | grep -qi '^Bad User$'; then
  sed -i '/^\s*\[global\]/a\    map to guest = Bad User' "$conf"
fi
cat >> "$conf" <<EOF

# BEGIN OLD-SHARED
[old-disk]
    path = $mp
    browseable = yes
    read only = no
    guest ok = yes
    guest only = yes
    force user = $user
    hosts allow = $lan 127.0.0.1
    hosts deny = ALL
    root preexec = /usr/bin/mountpoint -q "$mp"
    root preexec close = yes
    create mask = 0664
    directory mask = 0775
# END OLD-SHARED
EOF
testparm -s >/dev/null
systemctl enable smbd
systemctl reload-or-restart smbd
trap - ERR
echo "Shared $mp; backup: $backup"
echo "If UFW blocks SMB, allow TCP 445 from $lan only."
