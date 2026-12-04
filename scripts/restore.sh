#!/bin/bash
set -euo pipefail
source /etc/storage-backup/env
export RESTIC_REPOSITORY RESTIC_PASSWORD_FILE
restic snapshots
read -rp 'Snapshot ID: ' id
[[ $id =~ ^[a-f0-9]{8,64}$ ]] || exit 1
read -rp 'Absolute path within snapshot to restore: ' path
[[ $path == /* ]] || exit 1
target=$(mktemp -d /var/tmp/storage-restore.XXXXXX)
chmod 700 "$target"
restic restore "$id" --include "$path" --target "$target"
echo "Inspect restored data in $target; no live files overwritten."
