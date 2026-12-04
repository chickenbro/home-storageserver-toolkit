#!/usr/bin/env bash
set -euo pipefail
umask 077
export RCLONE_CONFIG=/lab-backup/rclone.conf
export RESTIC_PASSWORD_FILE=/lab-backup/password
mkdir -p /lab-backup /lab-restore
if [[ ! -s $RESTIC_PASSWORD_FILE ]]; then
    openssl rand -hex 32 >"$RESTIC_PASSWORD_FILE"
fi
echo '1. Local Docker Volume (/lab-backup/repository)'
echo '2. Google Drive (storage-backup-lab)'
echo '0. Thoat'
read -rp 'Chon so: ' target
case "$target" in
    1) export RESTIC_REPOSITORY=/lab-backup/repository ;;
    2)
        if ! rclone listremotes | grep -Fxq 'labdrive:'; then
            echo 'Dang nhap Google test account. Neu headless, chon No va chay rclone authorize tren PC.'
            rclone config create labdrive drive scope drive
        fi
        rclone config redacted labdrive | grep -Eq '^type = drive$' || {
            echo 'Remote labdrive phai la Google Drive.'
            exit 1
        }
        rclone lsd labdrive: >/dev/null
        export RESTIC_REPOSITORY=rclone:labdrive:storage-backup-lab
        ;;
    *) exit 0 ;;
esac
if ! restic cat config >/dev/null 2>&1; then
    if [[ $target == 1 ]]; then
        mkdir -p "$RESTIC_REPOSITORY"
        [[ -z $(ls -A "$RESTIC_REPOSITORY") ]] || {
            echo 'Thu muc repository khong trong; kiem tra lai password.'
            exit 1
        }
    else
        rclone mkdir labdrive:storage-backup-lab
        existing=$(rclone lsf labdrive:storage-backup-lab --max-depth 1)
        [[ -z $existing ]] || {
            echo 'Repository exists; recover original password.'
            exit 1
        }
    fi
    read -rp 'Nhap INIT (hoac chon 1) de tao repository lab (0 huy): ' answer
    [[ $answer == INIT || $answer == 1 ]] || exit 0
    restic init
fi
backup_paths=()
for path in /storage/projects /var/lib/toolkit /var/lib/samba/private /accounts; do
    if [[ -e $path ]]; then
        backup_paths+=("$path")
    fi
done
while true; do
    echo '1. Backup ngay (dong CAD truoc)'
    echo '2. Danh sach snapshot'
    echo '3. Restore vao thu muc rieng'
    echo '4. Kiem tra repository'
    echo '0. Thoat'
    read -rp 'Chon so: ' action || exit 0
    case "$action" in
        1) restic backup "${backup_paths[@]}" ;;
        2) restic snapshots ;;
        3)
            mapfile -t snap_ids < <(restic snapshots --json | python3 -c '
import json, sys
for idx, item in enumerate(json.load(sys.stdin), 1):
    uid = item["id"]
    sid = item.get("short_id") or uid[:8]
    tm = item.get("time", "")
    print(f"{idx}\t{uid}\t{sid}\t{tm}")
')
            if ((${#snap_ids[@]} == 0)); then
                echo 'Chua co snapshot nao.'
                continue
            fi
            for line in "${snap_ids[@]}"; do
                IFS=$'\t' read -r idx full_id short_id snap_time <<<"$line"
                printf '%s. %s (%s)\n' "$idx" "$short_id" "$snap_time"
            done
            echo '0. Huy'
            read -rp 'Chon so thu tu snapshot (hoac nhap Snapshot ID / latest): ' sel
            [[ $sel == 0 ]] && continue
            if [[ $sel =~ ^[1-9][0-9]*$ ]] && ((sel <= ${#snap_ids[@]})); then
                IFS=$'\t' read -r _ id _ _ <<<"${snap_ids[sel - 1]}"
            elif [[ $sel =~ ^([a-f0-9]{8,64}|latest)$ ]]; then
                id=$sel
            else
                echo 'Lua chon snapshot khong hop le.'
                continue
            fi
            dest=$(mktemp -d /lab-restore/restore.XXXXXXXX)
            chmod 700 "$dest"
            restic restore "$id" --target "$dest"
            echo "Restore: $dest"
            ;;
        4) restic check --read-data ;;
        0) exit 0 ;;
        *) echo 'Lua chon khong hop le.' ;;
    esac
done
