#!/usr/bin/env bash
set -euo pipefail
umask 077

WG_DIR="/etc/wireguard"
CLIENTS_DIR="$WG_DIR/clients"
CONF="$WG_DIR/wg0.conf"

ensure_server_up() {
    mkdir -p "$CLIENTS_DIR"
    if [[ ! -s "$WG_DIR/server.key" ]]; then
        wg genkey >"$WG_DIR/server.key"
        wg pubkey <"$WG_DIR/server.key" >"$WG_DIR/server.pub"
    fi
    local srv_key
    srv_key=$(cat "$WG_DIR/server.key")
    if [[ ! -f "$CONF" ]]; then
        printf '[Interface]\nAddress = 10.10.10.1/24\nListenPort = 51820\nPrivateKey = %s\n' "$srv_key" >"$CONF"
    fi

    if ! ip link show wg0 >/dev/null 2>&1; then
        ip link add wg0 type wireguard
    fi
    if ! ip -4 addr show dev wg0 | grep -q '10\.10\.10\.1/24'; then
        ip -4 addr add 10.10.10.1/24 dev wg0
    fi
    local stripped
    stripped=$(mktemp)
    grep -Ev '^\s*(Address|DNS|MTU|Table|PostUp|PostDown|PreUp|PreDown|SaveConfig)\s*=' "$CONF" >"$stripped"
    wg setconf wg0 "$stripped"
    rm -f "$stripped"
    ip link set mtu 1420 up dev wg0
}

add_peer() {
    local name="${1:-}"
    local octet="${2:-}"
    local host="${3:-127.0.0.1}"

    [[ $name =~ ^[a-zA-Z0-9_-]{1,48}$ ]] || {
        echo "Invalid peer name" >&2
        exit 1
    }
    [[ $octet =~ ^[0-9]{1,3}$ ]] && ((10#$octet >= 2 && 10#$octet <= 254)) || {
        echo "Octet must be 2..254" >&2
        exit 1
    }
    [[ $host =~ ^[a-zA-Z0-9.-]{1,128}$ ]] || {
        echo "Invalid endpoint host" >&2
        exit 1
    }
    octet=$((10#$octet))
    ensure_server_up

    local client_conf="$CLIENTS_DIR/$name.conf"
    [[ ! -e "$client_conf" ]] || {
        echo "Peer '$name' already exists" >&2
        exit 1
    }
    local ip="10.10.10.$octet/32"
    if grep -Fq "AllowedIPs = $ip" "$CONF"; then
        echo "Tunnel IP $ip is already assigned" >&2
        exit 1
    fi

    local key pub srv_pub
    key=$(wg genkey)
    pub=$(printf '%s' "$key" | wg pubkey)
    srv_pub=$(wg show wg0 public-key)

    cat >"$client_conf" <<EOF
[Interface]
PrivateKey = $key
Address = $ip

[Peer]
PublicKey = $srv_pub
Endpoint = $host:51820
AllowedIPs = 10.10.10.1/32
PersistentKeepalive = 25
EOF
    chmod 640 "$client_conf"
    printf '%s\n' "$pub" >"$client_conf.pub"
    cp -a "$CONF" "$CONF.bak"
    printf '\n# BEGIN %s\n[Peer]\nPublicKey = %s\nAllowedIPs = %s\n# END %s\n' "$name" "$pub" "$ip" "$name" >>"$CONF"
    wg set wg0 peer "$pub" allowed-ips "$ip"
    echo "Created WireGuard peer '$name' ($ip -> $host:51820)"
}

revoke_peer() {
    local name="${1:-}"
    [[ $name =~ ^[a-zA-Z0-9_-]{1,48}$ ]] || {
        echo "Invalid peer name" >&2
        exit 1
    }
    ensure_server_up
    local client_conf="$CLIENTS_DIR/$name.conf"
    [[ -f "$client_conf.pub" ]] || {
        echo "Unknown peer '$name'" >&2
        exit 1
    }
    local pub
    pub=$(cat "$client_conf.pub")
    wg set wg0 peer "$pub" remove || true
    sed -i "/^# BEGIN $name$/,/^# END $name$/d" "$CONF"
    rm -f "$client_conf" "$client_conf.pub"
    echo "Revoked WireGuard peer '$name'"
}

client_daemon() {
    local active_hash=""
    while true; do
        local peer_name="lab-client"
        if [[ -s "/wg-shared/active_client" ]]; then
            peer_name=$(tr -cd 'a-zA-Z0-9_-' <"/wg-shared/active_client")
        fi
        local conf_src="/wg-shared/clients/${peer_name}.conf"
        if [[ -s "$conf_src" ]]; then
            local cur_hash
            cur_hash=$(sha256sum "$conf_src" | awk '{print $1}')
            if [[ "$cur_hash" != "$active_hash" ]]; then
                ip link del wg0 >/dev/null 2>&1 || true
                local addr priv pub keep
                addr=$(awk -F' = ' '/^Address = / {print $2}' "$conf_src")
                priv=$(awk -F' = ' '/^PrivateKey = / {print $2}' "$conf_src")
                pub=$(awk -F' = ' '/^PublicKey = / {print $2}' "$conf_src")
                keep=$(awk -F' = ' '/^PersistentKeepalive = / {print $2}' "$conf_src")
                local keyf
                keyf=$(mktemp)
                printf '%s\n' "$priv" >"$keyf"
                ip link add wg0 type wireguard
                ip -4 addr add "$addr" dev wg0
                wg set wg0 private-key "$keyf" peer "$pub" endpoint storage:51820 allowed-ips 10.10.10.1/32 persistent-keepalive "${keep:-25}"
                rm -f "$keyf"
                ip link set mtu 1420 up dev wg0
                ip route replace 10.10.10.1/32 dev wg0
                active_hash="$cur_hash"
            fi
            timeout 2 bash -c 'exec 3<>/dev/tcp/10.10.10.1/445' >/dev/null 2>&1 || true
        else
            if ip link show wg0 >/dev/null 2>&1; then
                ip link del wg0 >/dev/null 2>&1 || true
                active_hash=""
            fi
        fi
        sleep 2
    done
}

cmd="${1:-status}"
shift || true
case "$cmd" in
    up)
        ensure_server_up
        if [[ "${LAB_VPN_AUTOPROVISION:-1}" == "1" ]] && [[ ! -f "$CLIENTS_DIR/lab-client.conf" ]]; then
            add_peer "lab-client" "2" "127.0.0.1" >/dev/null
        fi
        ;;
    add) add_peer "$@" ;;
    revoke) revoke_peer "$@" ;;
    status)
        ensure_server_up
        wg show wg0
        ;;
    client-daemon) client_daemon ;;
    *)
        echo "Usage: lab-vpn {up|add|revoke|status|client-daemon}" >&2
        exit 1
        ;;
esac
