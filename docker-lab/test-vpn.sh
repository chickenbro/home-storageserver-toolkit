#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
cd "$(dirname "$0")/.."
p="storage-vpn-test-$$"
export PORTAL_PASSWORD="VpnPortalTestPassword2026!"

# Isolated Compose override without binding host ports
tmp_override=$(mktemp)
cat >"$tmp_override" <<YAML
services:
  storage:
    image: ${p}-img:latest
    cap_add:
      - NET_ADMIN
    environment:
      LAB_VPN_ENABLED: "1"
      PORTAL_PASSWORD: \${PORTAL_PASSWORD}
    volumes:
      - wireguard:/etc/wireguard
  vpn-client:
    image: ${p}-img:latest
    build:
      context: "$PWD"
    entrypoint: ["/usr/local/sbin/lab-vpn", "client-daemon"]
    cap_add:
      - NET_ADMIN
    depends_on:
      - storage
    volumes:
      - wireguard:/wg-shared:ro
volumes:
  wireguard:
YAML

dc() { docker compose -p "$p" -f docker-lab/test-compose.yaml -f "$tmp_override" "$@"; }
trap 'dc down -v >/dev/null 2>&1 || true; docker rmi "${p}-img:latest" >/dev/null 2>&1 || true; rm -f "$tmp_override"' EXIT

dc up -d --build
for _ in {1..30}; do
    if dc exec -T storage test -f /run/samba/smbd.pid && dc exec -T storage test -d /sys/class/net/wg0 && dc exec -T storage pgrep -f storage-portal.py >/dev/null; then
        break
    fi
    sleep 1
done

# Wait for initial lab-client WireGuard handshake
for _ in {1..20}; do
    if dc exec -T vpn-client test -d /sys/class/net/wg0; then
        break
    fi
    sleep 1
done

# 1. Verify strict split-tunnel routing inside vpn-client (only 10.10.10.1/32 goes to wg0, NOT default route!)
dc exec -T vpn-client bash -euo pipefail -c '
ip route show | grep -Fq "10.10.10.1 dev wg0"
! ip route show default | grep -Fq "wg0"
'

# 2. Via Web Portal API: create PRJ001 + designer01, add new VPN peer laptop-qa (10.10.10.9/32), switch vpn-client to laptop-qa
dc exec -T storage python3 - <<'PY'
import base64
import http.client
import json
import time

AUTH = "Basic " + base64.b64encode(b"admin:VpnPortalTestPassword2026!").decode()

def req(method, path, payload=None, csrf=None):
    c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=15)
    hdrs = {"Host": "localhost:8080", "Authorization": AUTH}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode()
        hdrs["Content-Type"] = "application/json"
    if csrf:
        hdrs["X-CSRF-Token"] = csrf
    c.request(method, path, body=body, headers=hdrs)
    r = c.getresponse()
    raw = r.read().decode()
    c.close()
    return r.status, json.loads(raw)

st_code, st = req("GET", "/api/state")
assert st_code == 200
assert st["vpn"]["interface_up"] is True, st["vpn"]
csrf = st["csrf"]

assert req("POST", "/api/action", {"action": "project", "project": "PRJ001"}, csrf)[0] == 200
assert req(
    "POST",
    "/api/action",
    {
        "action": "create-user",
        "user": "designer01",
        "password": "DesignerVpnPassword1!",
        "roles": ["Designer"],
        "projects": ["PRJ001"],
    },
    csrf,
)[0] == 200

# Add peer laptop-qa (10.10.10.9/32) via Portal API & inspect its .conf
code_add, res_add = req(
    "POST",
    "/api/action",
    {"action": "vpn-add", "peer": "laptop-qa", "octet": "9", "hostname": "127.0.0.1"},
    csrf,
)
assert code_add == 200, res_add

code_cf, cf_data = req("GET", "/api/vpn-config?peer=laptop-qa")
assert code_cf == 200, cf_data
assert "AllowedIPs = 10.10.10.1/32" in cf_data["config"]
assert "0.0.0.0/0" not in cf_data["config"]

# Switch vpn-client container to laptop-qa
code_sw, _ = req("POST", "/api/action", {"action": "vpn-activate-client", "peer": "laptop-qa"}, csrf)
assert code_sw == 200
PY

# 3. Wait up to 8s for vpn-client to switch to 10.10.10.9 and test real SMB3 read/write over //10.10.10.1/PRJ001!
for _ in {1..15}; do
    if dc exec -T vpn-client ip -4 addr show dev wg0 2>/dev/null | grep -Fq "10.10.10.9/32"; then
        break
    fi
    sleep 1
done

dc exec -T vpn-client bash -euo pipefail -c '
printf "encrypted-over-wireguard-smb3\n" >/tmp/vpn.txt
smbclient //10.10.10.1/PRJ001 -U "designer01%DesignerVpnPassword1!" -c "put /tmp/vpn.txt vpn.txt; get vpn.txt /tmp/vpn-back.txt" >/dev/null
cmp -s /tmp/vpn.txt /tmp/vpn-back.txt
'

# 4. Verify Portal telemetry reports laptop-qa connected == True & rx/tx bytes > 0, then REVOKE laptop-qa via Portal!
dc exec -T storage python3 - <<'PY'
import base64
import http.client
import json

AUTH = "Basic " + base64.b64encode(b"admin:VpnPortalTestPassword2026!").decode()
c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=15)
c.request("GET", "/api/state", headers={"Host": "localhost:8080", "Authorization": AUTH})
st = json.loads(c.getresponse().read().decode())
c.close()

qa_peer = [p for p in st["vpn"]["peers"] if p["name"] == "laptop-qa"][0]
assert qa_peer["connected"] is True, qa_peer
assert qa_peer["rx_bytes"] > 0 and qa_peer["tx_bytes"] > 0, qa_peer

c2 = http.client.HTTPConnection("127.0.0.1", 8080, timeout=15)
c2.request(
    "POST",
    "/api/action",
    body=json.dumps({"action": "vpn-revoke", "peer": "laptop-qa", "confirm": "REVOKE"}).encode(),
    headers={
        "Host": "localhost:8080",
        "Authorization": AUTH,
        "Content-Type": "application/json",
        "X-CSRF-Token": st["csrf"],
    },
)
r2 = c2.getresponse()
assert r2.status == 200, r2.read().decode()
c2.close()
PY

# 5. Verify revoked peer can no longer reach //10.10.10.1/PRJ001 over WireGuard!
sleep 3
if dc exec -T vpn-client timeout 4 smbclient //10.10.10.1/PRJ001 -U "designer01%DesignerVpnPassword1!" -c "ls" >/dev/null 2>&1; then
    echo "FAIL: Revoked VPN peer still accessed 10.10.10.1" >&2
    exit 1
fi

echo "PASS: Docker WireGuard VPN + Split-Tunnel + SMB3 over 10.10.10.1 + Portal Add/Switch/Revoke verified"
