#!/bin/bash
set -euo pipefail
umask 077
mkdir -p /etc/storage-backup
export RCLONE_CONFIG=/root/.config/rclone/rclone.conf
mkdir -p /root/.config/rclone
echo '===== GOOGLE DRIVE BACKUP ====='
echo '1. Ket noi Google Drive moi'
echo '2. Su dung ket noi da co'
echo '0. Quay lai'
read -rp 'Chon so: ' choice
case "$choice" in
    1)
        remote=gdrive
        if rclone listremotes | grep -Fxq "$remote:"; then
            echo 'gdrive da ton tai. Chon 2 de su dung; khong ghi de token.'
            exit 1
        fi
        echo 'Dang nhap bang tai khoan Google Drive chuyen dung cua cong ty.'
        echo 'Neu server khong co trinh duyet, chon No khi rclone hoi browser.'
        echo 'Chay lenh rclone authorize hien thi tren PC co rclone va browser.'
        echo 'Copy token ve server; khong gui token qua chat.'
        rclone config create "$remote" drive scope drive
        ;;
    2)
        mapfile -t remotes < <(rclone listremotes)
        (("${#remotes[@]}" > 0)) || { echo 'Chua co ket noi. Chon 1.'; exit 1; }
        for i in "${!remotes[@]}"; do
            printf '%s. %s\n' "$((i+1))" "${remotes[i]}"
        done
        read -rp 'Chon so: ' n
        [[ $n =~ ^[1-9][0-9]{0,5}$ ]] && ((n <= ${#remotes[@]})) || exit 1
        remote=${remotes[n-1]%:}
        ;;
    0) exit 0 ;;
    *) exit 1 ;;
esac
[[ $remote =~ ^[a-zA-Z0-9_-]+$ ]] || exit 1
rclone config redacted "$remote" | grep -Eq '^type = drive
printf 'RESTIC_REPOSITORY=rclone:%s:storage-backup\nRESTIC_PASSWORD_FILE=/etc/storage-backup/password\nRCLONE_CONFIG=/root/.config/rclone/rclone.conf\n' "$remote" > /etc/storage-backup/env
if [[ ! -s /etc/storage-backup/password ]]; then openssl rand -hex 32 > /etc/storage-backup/password; fi
source /etc/storage-backup/env; export RESTIC_REPOSITORY RESTIC_PASSWORD_FILE
if ! restic cat config >/dev/null; then
    echo 'Chi khoi tao neu thu muc backup moi va trong.'
    existing=$(rclone lsf "$remote:storage-backup" --max-depth 1 2>/dev/null) || {
        rclone mkdir "$remote:storage-backup"
        existing=$(rclone lsf "$remote:storage-backup" --max-depth 1)
    }
    [[ -z $existing ]] || { echo 'Repository khong trong; kiem tra password/quyen truy cap.'; exit 1; }
    read -rp 'Nhap INIT de tao backup repository moi: ' a
    [[ $a == INIT ]] || exit 1
    restic init
fi
install -m 700 "$(dirname "$0")/backup-run.sh" /usr/local/sbin/storage-backup
cat > /etc/systemd/system/storage-backup.service <<EOF
[Service]
Type=oneshot
EnvironmentFile=/etc/storage-backup/env
ExecStart=/usr/local/sbin/storage-backup
EOF
cat > /etc/systemd/system/storage-backup.timer <<EOF
[Timer]
OnCalendar=*-*-* 02:00:00
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload
systemctl enable --now storage-backup.timer
echo 'Backup tu dong 02:00 theo gio server. Chon menu 19 de backup ngay.'
echo 'Luu an toan /etc/storage-backup/password va rclone.conf de khoi phuc.'
 || { echo 'Remote phai la Google Drive.'; exit 1; }
rclone lsd "$remote:" >/dev/null
echo 'Google Drive: ket noi thanh cong.'
if [[ -f /etc/storage-backup/env ]] && ! grep -Fxq "RESTIC_REPOSITORY=rclone:$remote:storage-backup" /etc/storage-backup/env; then
    echo 'Da co repository khac. Khong tu dong thay doi backup target.'
    exit 1
fi
printf 'RESTIC_REPOSITORY=rclone:%s:storage-backup\nRESTIC_PASSWORD_FILE=/etc/storage-backup/password\nRCLONE_CONFIG=/root/.config/rclone/rclone.conf\n' "$remote" > /etc/storage-backup/env
if [[ ! -s /etc/storage-backup/password ]]; then openssl rand -hex 32 > /etc/storage-backup/password; fi
source /etc/storage-backup/env; export RESTIC_REPOSITORY RESTIC_PASSWORD_FILE
restic cat config >/dev/null || { read -rp 'Initialize NEW repository? Type INIT: ' a; [[ $a == INIT ]] || exit 1; restic init; }
install -m 700 "$(dirname "$0")/backup-run.sh" /usr/local/sbin/storage-backup
cat > /etc/systemd/system/storage-backup.service <<EOF
[Service]
Type=oneshot
EnvironmentFile=/etc/storage-backup/env
ExecStart=/usr/local/sbin/storage-backup
EOF
cat > /etc/systemd/system/storage-backup.timer <<EOF
[Timer]
OnCalendar=*-*-* 02:00:00
Persistent=true
[Install]
WantedBy=timers.target
EOF
systemctl daemon-reload; systemctl enable --now storage-backup.timer
