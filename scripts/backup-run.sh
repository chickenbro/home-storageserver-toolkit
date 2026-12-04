#!/bin/bash
set -euo pipefail
mountpoint -q /storage/projects
mountpoint -q /archive
stamp=backup-$(date -u +%Y%m%dT%H%M%SZ)
zfs snapshot -r storage/projects@"$stamp"
cleanup() {
    zfs destroy -r storage/projects@"$stamp" || true
    zfs destroy -r archive@"$stamp" || true
}
trap cleanup EXIT
zfs snapshot -r archive@"$stamp"
# Bind each dataset snapshot into a stable path in a private mount namespace.
export stamp
unshare --mount --propagation private bash -euo pipefail -c '
 base=/run/storage-backup-view; mkdir -p "$base"
 trap '\''umount -R "$base" 2>/dev/null || true'\'' EXIT
 while IFS=$'\''\t'\'' read -r ds mp; do
  [[ $mp == /* ]] || exit 1
  dest="$base/${ds//\//_}"; mkdir -p "$dest"
  mount --bind "$mp/.zfs/snapshot/$stamp" "$dest"
 done < <(zfs list -H -o name,mountpoint -r storage/projects archive)
 restic backup "$base" /var/lib/toolkit /var/lib/samba /etc/samba /etc/wireguard /etc/passwd /etc/group /etc/shadow /etc/gshadow /etc/duckdns /etc/nut /etc/nftables.d
'
restic check
