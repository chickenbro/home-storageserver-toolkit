#!/bin/bash
set -euo pipefail
umask 077
mkdir -p /etc/wireguard/clients
c=/etc/wireguard/wg0.conf
if [[ ! -e $c ]]; then
    printf '[Interface]\nAddress = 10.10.10.1/24\nListenPort = 51820\nPrivateKey = %s\n' "$(wg genkey)" >"$c"
fi
systemctl enable --now wg-quick@wg0
printf '1. Add peer\n2. Revoke peer\n0. Exit\n'
read -rp 'Select number or action (1 add / 2 revoke / 0 exit): ' action
case $action in
    1 | add) action=add ;;
    2 | revoke) action=revoke ;;
    *) exit 0 ;;
esac
read -rp 'Client name: ' name
[[ $name =~ ^[a-zA-Z0-9_-]+$ ]] || exit 1
f=/etc/wireguard/clients/$name.conf
if [[ $action == revoke ]]; then
    [[ -f $f.pub ]] || exit 1
    pub=$(cat "$f.pub")
    wg set wg0 peer "$pub" remove
    sed -i "/^# BEGIN $name$/,/^# END $name$/d" "$c"
    rm -f "$f" "$f.pub"
    exit
fi
[[ ! -e $f ]] || exit 1
read -rp 'Client IP last octet (2-254): ' n
[[ $n =~ ^[0-9]{1,3}$ ]] && ((10#$n >= 2 && 10#$n <= 254)) || exit 1
n=$((10#$n))
ip=10.10.10.$n/32
! grep -Fq "AllowedIPs = $ip" "$c" || exit 1
read -rp 'DuckDNS hostname: ' host
[[ $host =~ ^[a-z0-9-]+\.duckdns\.org$ ]] || exit 1
key=$(wg genkey)
pub=$(printf '%s' "$key" | wg pubkey)
server=$(wg show wg0 public-key)
printf '[Interface]\nPrivateKey = %s\nAddress = %s\n[Peer]\nPublicKey = %s\nEndpoint = %s:51820\nAllowedIPs = 10.10.10.1/32\nPersistentKeepalive = 25\n' "$key" "$ip" "$server" "$host" >"$f"
printf '%s\n' "$pub" >"$f.pub"
cp -a "$c" "$c.bak"
printf '\n# BEGIN %s\n[Peer]\nPublicKey = %s\nAllowedIPs = %s\n# END %s\n' "$name" "$pub" "$ip" "$name" >>"$c"
wg set wg0 peer "$pub" allowed-ips "$ip"
echo "Private client config: $f"
read -rp 'Display private client QR on this trusted console? [y/N] ' a
if [[ $a == y ]]; then qrencode -t ANSIUTF8 <"$f"; fi
