#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || {
    echo 'Run with sudo'
    exit 1
}
cd "$(dirname "$0")"
apt-get install -y curl ca-certificates
install -d -m 700 /etc/duckdns
install -d /usr/local/libexec
install -m 755 update.sh /usr/local/libexec/duckdns-update
install -m 644 duckdns.service duckdns.timer /etc/systemd/system/
if [[ ! -f /etc/duckdns/credentials ]]; then
    read -rp 'DuckDNS subdomain (without .duckdns.org): ' domain
    read -rsp 'DuckDNS token: ' token
    echo
    [[ "$domain" =~ ^[a-z0-9-]+$ && "$token" =~ ^[a-zA-Z0-9-]+$ ]] || exit 1
    umask 077
    printf 'DUCKDNS_DOMAIN=%s\nDUCKDNS_TOKEN=%s\n' "$domain" "$token" >/etc/duckdns/credentials
fi
chmod 600 /etc/duckdns/credentials
systemctl daemon-reload
systemctl start duckdns.service
systemctl enable --now duckdns.timer
