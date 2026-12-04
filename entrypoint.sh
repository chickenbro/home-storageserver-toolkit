#!/bin/bash
set -eu
mkdir -p /run/samba
for n in passwd group shadow gshadow; do
    if [ -f "/accounts/$n" ]; then
        cp -p "/accounts/$n" "/etc/$n"
    fi
done
storage-admin --init
if [ "${LAB_VPN_ENABLED:-0}" = "1" ]; then
    /usr/local/sbin/lab-vpn up || echo "WARN: lab-vpn requires CAP_NET_ADMIN" >&2
fi
portal_pw="${PORTAL_PASSWORD:-}"
if [ "${#portal_pw}" -ge 16 ]; then
    python3 /usr/local/sbin/storage-portal.py &
fi
exec smbd --foreground --no-process-group
