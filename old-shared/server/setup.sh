#!/usr/bin/env bash
set -euo pipefail

[[ $EUID == 0 ]] || {
    echo "Run with sudo"
    exit 1
}

disk=${OLD_DISK:-/dev/sda1}
user=${SHARE_USER:-naman}
lan=${LAN_CIDR:-192.168.1.0/24}

id "$user" >/dev/null
uid=$(id -u "$user")
gid=$(id -g "$user")
[[ -b "$disk" ]] || {
    echo "Disk missing: $disk"
    exit 1
}

mp=$(findmnt -rn -S "$disk" -o TARGET | head -n1 || true)
if [[ -z "$mp" ]]; then
    lbl=$(blkid -s LABEL -o value "$disk" 2>/dev/null | tr -cd 'A-Za-z0-9._-' || true)
    mp=${MOUNT_DIR:-/media/$user/${lbl:-DATA}}
    [[ "$mp" != / && "$mp" != /boot* && "$mp" != /storage* ]] || exit 1
    [[ "$mp" != *$'\n'* && "$mp" != *'#'* && "$mp" != *';'* ]] || exit 1
    mkdir -p "$mp"
    chmod 755 "$(dirname "$mp")"
    fstype=$(blkid -s TYPE -o value "$disk" 2>/dev/null || true)
    if [[ "$fstype" == "ntfs" ]]; then
        mount -t ntfs-3g -o "uid=$uid,gid=$gid,umask=002" "$disk" "$mp" 2>/dev/null ||
            mount -t ntfs3 -o "force,uid=$uid,gid=$gid,umask=002" "$disk" "$mp"
    elif [[ "$fstype" == "exfat" || "$fstype" == "vfat" ]]; then
        mount -o "uid=$uid,gid=$gid,umask=002" "$disk" "$mp"
    else
        mount "$disk" "$mp"
    fi
fi

[[ -n "$mp" && "$mp" != / && "$mp" != /boot* && "$mp" != /storage* ]] || {
    echo "Unsafe mountpoint: $mp"
    exit 1
}
[[ "$mp" != *$'\n'* && "$mp" != *'#'* && "$mp" != *';'* ]] || exit 1
chmod 755 "$(dirname "$mp")"
runuser -u "$user" -- test -w "$mp" || {
    echo "Share user cannot write to $mp; fix mount permissions first"
    exit 1
}

uuid=$(blkid -s UUID -o value "$disk" 2>/dev/null || true)
fstype=$(blkid -s TYPE -o value "$disk" 2>/dev/null || true)
if [[ -n "$uuid" ]] && ! grep -q "$uuid" /etc/fstab; then
    if [[ "$fstype" == "ntfs" ]]; then
        if command -v ntfs-3g >/dev/null 2>&1; then
            echo "UUID=$uuid $mp ntfs-3g uid=$uid,gid=$gid,umask=002,nofail,x-systemd.device-timeout=5s 0 0 # old-shared" >>/etc/fstab
        else
            echo "UUID=$uuid $mp ntfs3 force,uid=$uid,gid=$gid,umask=002,nofail,x-systemd.device-timeout=5s 0 0 # old-shared" >>/etc/fstab
        fi
    elif [[ "$fstype" == "exfat" || "$fstype" == "vfat" ]]; then
        echo "UUID=$uuid $mp $fstype uid=$uid,gid=$gid,umask=002,nofail,x-systemd.device-timeout=5s 0 0 # old-shared" >>/etc/fstab
    elif [[ -n "$fstype" ]]; then
        echo "UUID=$uuid $mp $fstype defaults,nofail,x-systemd.device-timeout=5s 0 0 # old-shared" >>/etc/fstab
    fi
    mount -a
    systemctl daemon-reload
fi

if ! command -v smbd >/dev/null 2>&1; then
    apt-get update
    apt-get install -y samba
fi

conf=/etc/samba/smb.conf
backup=$(mktemp /etc/samba/smb.conf.old-shared.XXXXXX)
cp -p "$conf" "$backup"
trap 'cp -p "$backup" "$conf"' ERR

sed -i '/^# BEGIN OLD-SHARED$/,/^# END OLD-SHARED$/d' "$conf"
if grep -Eiq '^\s*\[old-disk\]' "$conf"; then
    echo "Existing unmanaged share; abort"
    cp -p "$backup" "$conf"
    exit 1
fi

if grep -Eiq '^\s*map to guest\s*=' "$conf"; then
    sed -i -E 's/^\s*map to guest\s*=.*/ map to guest = Bad User/I' "$conf"
else
    sed -i '/^\s*\[global\]/a\ map to guest = Bad User' "$conf"
fi

cat >>"$conf" <<EOF

# BEGIN OLD-SHARED
[old-disk]
    path = $mp
    browseable = yes
    read only = no
    guest ok = yes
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
if systemctl is-active --quiet smbd; then
    smbcontrol all reload-config || systemctl reload smbd
else
    systemctl start smbd
fi
trap - ERR

echo "Shared $mp persistently (UUID=${uuid:-none}); backup: $backup"
echo "If firewall blocks SMB, allow TCP 445 from $lan only."
