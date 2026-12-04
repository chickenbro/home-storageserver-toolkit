#!/bin/bash
set -euo pipefail
read -rp 'Trusted LAN IPv4 CIDR: ' lan
read -rp 'Admin IPv4 CIDR: ' admin
python3 - "$lan" "$admin" <<'PY'
import ipaddress,sys
for x in sys.argv[1:]:
 n=ipaddress.IPv4Network(x); assert n.prefixlen>0
PY
read -rp 'Local console available? Type APPLY: ' yes
[[ $yes == APPLY ]] || exit 1
mkdir -p /etc/nftables.d
nft list ruleset >/root/nftables-before-storage.nft
cat >/etc/nftables.d/storage.nft <<EOF
table inet storage_guard {
 chain input {
 type filter hook input priority 0; policy drop;
 iifname "wg0" ip daddr 10.10.10.1 ip saddr 10.10.10.0/24 tcp dport 445 counter accept
 iifname "wg0" counter drop
 iifname "lo" accept
 ct state established,related accept
 ip protocol icmp accept
 ip6 nexthdr ipv6-icmp accept
 udp sport 67 udp dport 68 accept
 udp dport 51820 accept
 ip saddr $lan tcp dport 445 accept
 ip saddr $admin tcp dport {22,8080,9090} accept
 }
 chain forward {
 type filter hook forward priority -10; policy accept;
 iifname "wg0" counter drop
 oifname "wg0" counter drop
 }
}
EOF
{
    if nft list table inet storage_guard >/dev/null 2>&1; then echo "delete table inet storage_guard"; fi
    cat /etc/nftables.d/storage.nft
} | nft -c -f -
# dedicated server only; preserve other tables
{
    if nft list table inet storage_guard >/dev/null 2>&1; then echo "delete table inet storage_guard"; fi
    cat /etc/nftables.d/storage.nft
} | nft -f -
cat >/etc/systemd/system/storage-firewall.service <<EOF
[Unit]
After=nftables.service
Before=smbd.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/storage-firewall-apply
[Install]
WantedBy=multi-user.target
EOF
cat >/usr/local/sbin/storage-firewall-apply <<'SH'
#!/bin/bash
set -euo pipefail
{ if nft list table inet storage_guard >/dev/null 2>&1; then echo 'delete table inet storage_guard'; fi; cat /etc/nftables.d/storage.nft; } | nft -f -
SH
chmod 755 /usr/local/sbin/storage-firewall-apply
systemctl daemon-reload
systemctl enable storage-firewall.service
