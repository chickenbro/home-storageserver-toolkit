#!/usr/bin/env bash
set -euo pipefail
umask 077
export RCLONE_CONFIG=/lab-backup/rclone.conf
export RESTIC_PASSWORD_FILE=/lab-backup/password
mkdir -p /lab-backup /lab-restore
if [[ ! -s $RESTIC_PASSWORD_FILE ]]; then
    openssl rand -hex 32 > "$RESTIC_PASSWORD_FILE"
fi
echo '1. Local Docker Volume'
echo '2. Google Drive (storage-backup-lab)'
read -rp 'Chon so: ' target
case "$target" in
    1) export RESTIC_REPOSITORY=/lab-backup/repository ;;
    2)
        if ! rclone listremotes | grep -Fxq 'labdrive:'; then
            echo 'Dang nhap Google test account. Neu headless, chon No va chay rclone authorize tren PC.'
            rclone config create labdrive drive scope drive
        fi
        rclone lsd labdrive: >/dev/null
        export RESTIC_REPOSITORY=rclone:labdrive:storage-backup-lab
        ;;
    *) exit 0 ;;
esac
if ! restic cat config >/dev/null; then
    if [[ $target == 1 ]]; then
        mkdir -p "$RESTIC_REPOSITORY"
        [[ -z $(ls -A "$RESTIC_REPOSITORY") ]] || exit 1
    else
        rclone mkdir labdrive:storage-backup-lab
        existing=$(rclone lsf labdrive:storage-backup-lab --max-depth 1)
        [[ -z $existing ]] || { echo 'Repository exists; recover original password.'; exit 1; }
    fi
    read -rp 'Nhap INIT de tao repository lab: ' answer
    [[ $answer == INIT ]] || exit 0
    restic init
fi
while true; do
    echo '1. Backup ngay (dong CAD truoc)'
    echo '2. Danh sach snapshot'
    echo '3. Restore vao thu muc rieng'
    echo '4. Kiem tra repository'
    echo '0. Thoat'
    read -rp 'Chon so: ' action || exit 0
    case "$action" in
        1) restic backup /storage/projects /var/lib/toolkit ;;
        2) restic snapshots ;;
        3)
            restic snapshots
            read -rp 'Snapshot ID (or latest): ' id
            [[ $id =~ ^([a-f0-9]{8,64}|latest)$ ]] || continue
            dest=$(mktemp -d /lab-restore/restore.XXXXXXXX)
            restic restore "$id" --target "$dest"
            echo "Restore: $dest"
            ;;
        4) restic check ;;
        0) exit 0 ;;
    esac
done
