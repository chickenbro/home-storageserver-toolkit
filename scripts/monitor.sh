#!/bin/bash
set -euo pipefail
install -m 755 "$(dirname "$0")/verify.sh" /usr/local/sbin/storage-verify
cat >/etc/systemd/system/storage-health.service <<'UNIT'
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/storage-verify
UNIT
cat >/etc/systemd/system/storage-health.timer <<'UNIT'
[Timer]
OnCalendar=hourly
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now storage-health.timer
systemctl enable --now smartmontools.service
systemctl enable --now zfs-scrub-monthly@storage.timer
