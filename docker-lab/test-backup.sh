#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
cd "$(dirname "$0")/.."
p="storage-backup-test-$$"
dc() { docker compose -p "$p" -f docker-lab/test-compose.yaml "$@"; }
trap 'dc down -v >/dev/null 2>&1 || true' EXIT

dc up -d --build
for _ in {1..30}; do
    if dc exec -T storage test -f /run/samba/smbd.pid; then break; fi
    sleep 1
done

# Phase 1: Initialize project/user, create files, run initial + incremental backup via lab-backup
dc exec -T storage bash -euo pipefail -c '
printf "%s\n" 3 1 1 2 designer01 4 LabPass123! LabPass123! 5 1 1 1 0 | storage-admin >/dev/null
printf "cad-drawing-version-1\n" >/tmp/v1.dwg
printf "critical-file-to-recover-after-delete\n" >/tmp/keep.dwg
smbclient //127.0.0.1/PRJ001 -U "designer01%LabPass123!" -c "put /tmp/v1.dwg design.dwg; put /tmp/keep.dwg deleted_later.dwg" >/dev/null

sha256sum /storage/projects/PRJ001/design.dwg >/var/lib/toolkit/v1.sha256
sha256sum /storage/projects/PRJ001/deleted_later.dwg >/var/lib/toolkit/deleted.sha256
getfacl -p /storage/projects/PRJ001/design.dwg >/var/lib/toolkit/v1.acl

# Initialize local Restic repo and run Snapshot #1 (full backup) + repository check via lab-backup menu
printf "%s\n" 1 INIT 1 2 4 0 | lab-backup >/tmp/backup1.log
grep -q "snapshot .* saved" /tmp/backup1.log

# Modify design.dwg (v2), add incremental file, and delete deleted_later.dwg
printf "cad-drawing-version-2-incremental\n" >/tmp/v2.dwg
printf "incremental-spec\n" >/tmp/spec.txt
smbclient //127.0.0.1/PRJ001 -U "designer01%LabPass123!" -c "put /tmp/v2.dwg design.dwg; put /tmp/spec.txt spec.txt; del deleted_later.dwg" >/dev/null
test ! -e /storage/projects/PRJ001/deleted_later.dwg
sha256sum /storage/projects/PRJ001/design.dwg /storage/projects/PRJ001/spec.txt >/var/lib/toolkit/v2.sha256

# Run Snapshot #2 (incremental backup)
printf "%s\n" 1 1 0 | lab-backup >/tmp/backup2.log
grep -q "snapshot .* saved" /tmp/backup2.log
'
echo "PASS: local Restic init, full backup, and incremental backup completed"

# Phase 2: Destroy & recreate container to prove backup repo & password persistence
dc down
dc up -d
for _ in {1..30}; do
    if dc exec -T storage test -f /run/samba/smbd.pid; then break; fi
    sleep 1
done

dc exec -T storage bash -euo pipefail -c '
# Restore Snapshot #1 by selecting menu number 1, and Snapshot #2 via "latest"
printf "%s\n" 1 3 1 4 0 | lab-backup >/tmp/restore1.log
r1=$(awk "/^Restore: / {print \$2}" /tmp/restore1.log)
test -d "$r1"

printf "%s\n" 1 3 latest 0 | lab-backup >/tmp/restore2.log
r2=$(awk "/^Restore: / {print \$2}" /tmp/restore2.log)
test -d "$r2"

# Verify Snapshot #1 recovered deleted_later.dwg AND version 1 of design.dwg + exact POSIX ACLs
test "$(awk "{print \$1}" /var/lib/toolkit/v1.sha256)" = "$(sha256sum "$r1/storage/projects/PRJ001/design.dwg" | awk "{print \$1}")"
test "$(awk "{print \$1}" /var/lib/toolkit/deleted.sha256)" = "$(sha256sum "$r1/storage/projects/PRJ001/deleted_later.dwg" | awk "{print \$1}")"
getfacl -p "$r1/storage/projects/PRJ001/design.dwg" | sed "s|$r1||" >/tmp/restored.acl
diff -u /var/lib/toolkit/v1.acl /tmp/restored.acl

# Verify Snapshot #2 restored version 2 of design.dwg + incremental spec.txt, and deleted_later.dwg is absent in Snapshot #2
test ! -e "$r2/storage/projects/PRJ001/deleted_later.dwg"
test "$(awk "NR==1 {print \$1}" /var/lib/toolkit/v2.sha256)" = "$(sha256sum "$r2/storage/projects/PRJ001/design.dwg" | awk "{print \$1}")"
test "$(awk "NR==2 {print \$1}" /var/lib/toolkit/v2.sha256)" = "$(sha256sum "$r2/storage/projects/PRJ001/spec.txt" | awk "{print \$1}")"
'
echo "PASS: multi-version restore, deleted file recovery, checksums, POSIX ACLs, and backup persistence verified"
