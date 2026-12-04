#!/bin/bash
set -euo pipefail
umask 077
mkdir -p /etc/wireguard/clients
c=/etc/wireguard/wg0.conf
if [[ ! -e $c ]]; then
    printf '[Interface]\nAddress = 10.10.10.1/24\nListenPort = 51820\nPrivateKey = %s\n' "$(wg genkey)" >"$c"
fi
systemctl enable --now wg-quick@wg0
printf '1. Add peer (Storage-only)\n2. Revoke peer\n3. Add Admin peer (Full LAN + Storage)\n0. Exit\n'
read -rp 'Select number or action (1 add / 2 revoke / 3 add-lan / 0 exit): ' action
scope=storage
case $action in
    1 | add) action=add ;;
    3 | add-lan)
        action=add
        scope=lan
        ;;
    2 | revoke) action=revoke ;;
    *) exit 0 ;;
esac
read -rp 'Client name: ' name
[[ $name =~ ^[a-zA-Z0-9_-]+$ ]] || exit 1
f=/etc/wireguard/clients/$name.conf
m=/etc/wireguard/clients/$name.mode
if [[ $action == revoke ]]; then
    [[ -f $f.pub ]] || exit 1
    pub=$(cat "$f.pub")
    vip=$(awk -F' = ' '/^Address = / {sub(/\/.*/, "", $2); print $2}' "$f" 2>/dev/null || true)
    if [[ -n $vip ]] && nft list set inet storage_guard admin_vpn >/dev/null 2>&1; then
        nft delete element inet storage_guard admin_vpn "{ $vip }" 2>/dev/null || true
    fi
    wg set wg0 peer "$pub" remove
    sed -i "/^# BEGIN $name$/,/^# END $name$/d" "$c"
    rm -f "$f" "$f.pub" "$m"
    exit
fi
[[ ! -e $f ]] || exit 1
read -rp 'Client IP last octet (2-254): ' n
[[ $n =~ ^[0-9]{1,3}$ ]] && ((10#$n >= 2 && 10#$n <= 254)) || exit 1
n=$((10#$n))
vip=10.10.10.$n
ip=$vip/32
! grep -Fq "AllowedIPs = $ip" "$c" || exit 1
read -rp 'DuckDNS hostname: ' host
[[ $host =~ ^[a-z0-9-]+\.duckdns\.org$ ]] || exit 1
lan_suffix=""
if [[ $scope == lan ]]; then
    lan_cidr=""
    if [[ -s /etc/wireguard/lan_cidr ]]; then
        lan_cidr=$(tr -d '[:space:]' </etc/wireguard/lan_cidr)
    elif [[ -f /etc/nftables.d/storage.nft ]]; then
        lan_cidr=$(awk '/tcp dport 445 accept/ && /ip saddr/ {for(i=1;i<=NF;i++) if($i=="saddr") {print $(i+1); exit}}' /etc/nftables.d/storage.nft)
    fi
    [[ -n $lan_cidr ]] || {
        echo 'LAN CIDR not found; configure firewall first.' >&2
        exit 1
    }
    lan_suffix=", $lan_cidr"
fi
key=$(wg genkey)
pub=$(printf '%s' "$key" | wg pubkey)
server=$(wg show wg0 public-key)
printf '[Interface]\nPrivateKey = %s\nAddress = %s\n[Peer]\nPublicKey = %s\nEndpoint = %s:51820\nAllowedIPs = 10.10.10.1/32%s\nPersistentKeepalive = 25\n' "$key" "$ip" "$server" "$host" "$lan_suffix" >"$f"
printf '%s\n' "$pub" >"$f.pub"
printf '%s\n' "$scope" >"$m"
cp -a "$c" "$c.bak"
printf '\n# BEGIN %s\n[Peer]\nPublicKey = %s\nAllowedIPs = %s\n# END %s\n' "$name" "$pub" "$ip" "$name" >>"$c"
wg set wg0 peer "$pub" allowed-ips "$ip"
if [[ $scope == lan ]] && nft list set inet storage_guard admin_vpn >/dev/null 2>&1; then
    nft add element inet storage_guard admin_vpn "{ $vip }" 2>/dev/null || true
fi
echo "Private client config: $f"
read -rp 'Display private client QR on this trusted console? [y/N] ' a
if [[ $a == y ]]; then qrencode -t ANSIUTF8 <"$f"; fi
