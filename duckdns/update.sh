#!/bin/bash
set -euo pipefail
: "${DUCKDNS_DOMAIN:?Missing domain}" "${DUCKDNS_TOKEN:?Missing token}"
[[ "$DUCKDNS_DOMAIN" =~ ^[a-z0-9-]+$ ]]
[[ "$DUCKDNS_TOKEN" =~ ^[a-zA-Z0-9-]+$ ]]
result=$(printf 'url = "https://www.duckdns.org/update?domains=%s&token=%s&ip="\n' "$DUCKDNS_DOMAIN" "$DUCKDNS_TOKEN" | curl --ipv4 --config - --fail --silent --show-error --max-time 20)
[[ "$result" == OK ]] || {
    echo 'DuckDNS update failed' >&2
    exit 1
}
echo 'DuckDNS update OK'
