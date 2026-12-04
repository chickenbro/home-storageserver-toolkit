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
lan_mode=0
service_mode=0
for arg in "$@"; do
    case "$arg" in
        --service) service_mode=1 ;;
        --lan) lan_mode=1 ;;
    esac
done

bind_addr="127.0.0.1"
allowed_hosts=""
if ((lan_mode)); then
    bind_addr="0.0.0.0"
    lan_ip=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src") {print $(i+1); exit}}' || true)
    if [[ -n $lan_ip ]]; then
        allowed_hosts="${lan_ip}:8080"
    fi
    if [[ -n ${PORTAL_ALLOWED_HOSTS:-} ]]; then
        allowed_hosts="${allowed_hosts:+${allowed_hosts},}${PORTAL_ALLOWED_HOSTS}"
    fi
fi

if ((service_mode)); then
    umask 077
    install -d -m 700 /etc/storage-portal
    {
        printf 'PORTAL_PASSWORD=%s\n' "$PORTAL_PASSWORD"
        printf 'PORTAL_BIND=%s\n' "$bind_addr"
        printf 'PORTAL_ALLOWED_HOSTS=%s\n' "$allowed_hosts"
    } >/etc/storage-portal/env
    chmod 600 /etc/storage-portal/env
    cat >/etc/systemd/system/storage-portal.service <<EOF
[Unit]
Description=Home Storage Server Admin Portal (${bind_addr}:8080)
After=network-online.target smbd.service
Wants=network-online.target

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
    systemctl restart storage-portal.service
    echo "storage-portal.service active on http://${allowed_hosts:-127.0.0.1:8080} (username: admin)"
    exit 0
fi
export PORTAL_PASSWORD
export PORTAL_BIND="$bind_addr"
export PORTAL_ALLOWED_HOSTS="$allowed_hosts"
exec python3 server.py
