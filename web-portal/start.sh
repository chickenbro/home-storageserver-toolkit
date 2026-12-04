#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || {
    echo 'Use sudo'
    exit 1
}
if [[ -z ${PORTAL_PASSWORD:-} ]]; then
    read -rsp 'Portal admin password (16+ characters): ' PORTAL_PASSWORD
    echo
fi
((${#PORTAL_PASSWORD} >= 16)) || {
    echo 'PORTAL_PASSWORD must be at least 16 characters'
    exit 1
}
if [[ ${1:-} == --service ]]; then
    umask 077
    install -d -m 700 /etc/storage-portal
    printf 'PORTAL_PASSWORD=%s\n' "$PORTAL_PASSWORD" >/etc/storage-portal/env
    chmod 600 /etc/storage-portal/env
    cat >/etc/systemd/system/storage-portal.service <<EOF
[Unit]
Description=Home Storage Server Local Admin Portal (127.0.0.1:8080)
After=network.target smbd.service

[Service]
Type=simple
EnvironmentFile=/etc/storage-portal/env
WorkingDirectory=$PWD
ExecStart=/usr/bin/python3 $PWD/server.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
    chmod 644 /etc/systemd/system/storage-portal.service
    systemctl daemon-reload
    systemctl enable --now storage-portal.service
    echo 'storage-portal.service active on http://127.0.0.1:8080 (username: admin)'
    exit 0
fi
export PORTAL_PASSWORD
exec python3 server.py
