#!/bin/bash
set -euo pipefail
umask 077
mkdir -p /etc/storage-backup
rclone config
read -rp 'Existing rclone remote name: ' remote
[[ $remote =~ ^[a-zA-Z0-9_-]+$ ]] || exit 1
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
