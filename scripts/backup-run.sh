#!/bin/bash
set -euo pipefail
mountpoint -q /storage/projects
roots=(storage/projects)
if zpool list -H archive >/dev/null 2>&1 && mountpoint -q /archive; then
    roots+=(archive)
fi
stamp=backup-$(date -u +%Y%m%dT%H%M%SZ)
cleanup() {
    for ds in "${roots[@]}"; do
        zfs destroy -r "$ds@$stamp" 2>/dev/null || true
    done
}
trap cleanup EXIT
for ds in "${roots[@]}"; do
    zfs snapshot -r "$ds@$stamp"
done

mapfile -t snap_mounts < <(zfs list -H -o name,mountpoint -r "${roots[@]}")
for row in "${snap_mounts[@]}"; do
    IFS=$'\t' read -r _ mp <<<"$row"
    [[ $mp == /* ]] || exit 1
    stat "$mp/.zfs/snapshot/$stamp" >/dev/null
done

extra_paths=()
for p in /var/lib/toolkit /var/lib/samba /etc/samba /etc/wireguard /etc/passwd /etc/group /etc/shadow /etc/gshadow /etc/duckdns /etc/nut /etc/nftables.d; do
    if [[ -e $p ]]; then
        extra_paths+=("$p")
    fi
done

export stamp
unshare --mount --propagation private bash -euo pipefail -s "${roots[@]}" -- "${extra_paths[@]}" <<'INNER'
roots=()
while (($# > 0)); do
    [[ $1 == "--" ]] && { shift; break; }
    roots+=("$1")
    shift
done
extra_paths=("$@")
base=/run/storage-backup-view
mkdir -p "$base"
trap 'umount -R "$base" 2>/dev/null || true' EXIT
while IFS=$'\t' read -r ds mp; do
    [[ $mp == /* ]] || exit 1
    dest="$base/${ds//\//_}"
    mkdir -p "$dest"
    mount --bind "$mp/.zfs/snapshot/$stamp" "$dest"
done < <(zfs list -H -o name,mountpoint -r "${roots[@]}")
restic backup "$base" "${extra_paths[@]}"
INNER
restic check
