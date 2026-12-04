#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
cd "$(dirname "$0")/.."
p="storage-portal-test-$$"
export PORTAL_PASSWORD="PortalIntegrationTest2026!"
dc() { docker compose -p "$p" -f docker-lab/test-compose.yaml "$@"; }
trap 'dc down -v >/dev/null 2>&1 || true' EXIT

dc up -d --build
for _ in {1..30}; do
    if dc exec -T storage test -f /run/samba/smbd.pid && dc exec -T storage pgrep -f storage-portal.py >/dev/null; then
        break
    fi
    sleep 1
done

dc exec -T storage python3 - <<'PY'
import base64
import hashlib
import http.client
import json
import pathlib
import subprocess
import time

PW = "PortalIntegrationTest2026!"
AUTH = "Basic " + base64.b64encode(f"admin:{PW}".encode()).decode()

def req(method, path, payload=None, csrf=None, host="localhost:8080", auth=AUTH):
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=20)
    headers = {"Host": host}
    if auth:
        headers["Authorization"] = auth
    body = None
    if payload is not None:
        body = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    if csrf:
        headers["X-CSRF-Token"] = csrf
    conn.request(method, path, body=body, headers=headers)
    resp = conn.getresponse()
    raw = resp.read().decode()
    conn.close()
    return resp.status, dict(resp.getheaders()), raw

# 1. Verify Host, Auth, and CSP guards
st_host, _, _ = req("GET", "/api/state", host="attacker.invalid:8080")
assert st_host == 403, st_host
st_unauth, _, _ = req("GET", "/api/state", auth=None)
assert st_unauth == 401, st_unauth

st_html, hdrs, html_doc = req("GET", "/")
assert st_html == 200, st_html
assert "script-src 'self'" in hdrs.get("Content-Security-Policy", ""), hdrs
assert "Storage Server Manager" in html_doc
st_css, _, _ = req("GET", "/static/styles.css")
st_js, _, _ = req("GET", "/static/app.js")
assert st_css == 200 and st_js == 200, (st_css, st_js)

st_state, _, raw_state = req("GET", "/api/state")
assert st_state == 200
state = json.loads(raw_state)
csrf = state["csrf"]

# 2. Provision shares (PRJ001, FINANCE, LIBRARY) via Web Portal API
for share in ["PRJ001", "FINANCE", "LIBRARY"]:
    code, _, raw = req("POST", "/api/action", {"action": "project", "project": share}, csrf=csrf)
    assert code == 200, raw

# 3. Create multi-role user via Web Portal API and verify real Samba SMB3 RW access
code, _, raw = req(
    "POST",
    "/api/action",
    {
        "action": "create-user",
        "user": "designer01",
        "password": "DesignerStrongPassword1!",
        "roles": ["Designer"],
        "projects": ["PRJ001"],
    },
    csrf=csrf,
)
assert code == 200, raw

sample = pathlib.Path("/tmp/portal-cad.dwg")
sample.write_text("portal-managed-cad-v1\n")
expected_sha = hashlib.sha256(sample.read_bytes()).hexdigest()

subprocess.run(
    [
        "smbclient",
        "//127.0.0.1/PRJ001",
        "-U",
        "designer01%DesignerStrongPassword1!",
        "-c",
        "put /tmp/portal-cad.dwg portal-cad.dwg",
    ],
    check=True,
    stdout=subprocess.DEVNULL,
)

# Verify Share Inspector endpoint sees uploaded file & ACL
code_sh, _, raw_sh = req("GET", "/api/share?name=PRJ001")
assert code_sh == 200, raw_sh
entries = json.loads(raw_sh)["share"]["entries"]
assert any(e["name"] == "portal-cad.dwg" for e in entries), entries

# 4. Change role to Viewer via update-user -> verify SMB write denied, read allowed
code, _, raw = req(
    "POST",
    "/api/action",
    {
        "action": "update-user",
        "user": "designer01",
        "roles": ["Viewer"],
        "projects": ["PRJ001"],
    },
    csrf=csrf,
)
assert code == 200, raw

wr = subprocess.run(
    [
        "smbclient",
        "//127.0.0.1/PRJ001",
        "-U",
        "designer01%DesignerStrongPassword1!",
        "-c",
        "put /tmp/portal-cad.dwg denied.dwg",
    ],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
assert wr.returncode != 0, "Viewer should not be able to write"

subprocess.run(
    [
        "smbclient",
        "//127.0.0.1/PRJ001",
        "-U",
        "designer01%DesignerStrongPassword1!",
        "-c",
        "get portal-cad.dwg /tmp/readback.dwg",
    ],
    check=True,
    stdout=subprocess.DEVNULL,
)

# 5. Disable user via Portal -> verify SMB login blocked
code, _, raw = req(
    "POST",
    "/api/action",
    {"action": "status", "user": "designer01", "change": "Disable"},
    csrf=csrf,
)
assert code == 200, raw

dis = subprocess.run(
    [
        "smbclient",
        "//127.0.0.1/PRJ001",
        "-U",
        "designer01%DesignerStrongPassword1!",
        "-c",
        "ls",
    ],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
assert dis.returncode != 0, "Disabled user must be denied SMB login"

# Re-enable and reset password via Portal -> verify login works with new password
code, _, raw = req(
    "POST",
    "/api/action",
    {"action": "status", "user": "designer01", "change": "Enable"},
    csrf=csrf,
)
assert code == 200, raw
code, _, raw = req(
    "POST",
    "/api/action",
    {"action": "password", "user": "designer01", "password": "NewPortalPassword2026!"},
    csrf=csrf,
)
assert code == 200, raw
subprocess.run(
    [
        "smbclient",
        "//127.0.0.1/PRJ001",
        "-U",
        "designer01%NewPortalPassword2026!",
        "-c",
        "ls",
    ],
    check=True,
    stdout=subprocess.DEVNULL,
)

# 6. Background Restic init -> backup -> snapshots -> check -> restore via Portal API
def wait_job(job_id):
    for _ in range(60):
        _, _, rs = req("GET", "/api/state")
        st = json.loads(rs)
        for j in st["jobs"]:
            if j["id"] == job_id and j["status"] in ("Completed", "Failed"):
                assert j["status"] == "Completed", j
                return j, st
        time.sleep(0.5)
    raise AssertionError(f"Job {job_id} timed out")

for payload in [
    {"action": "lab-init", "target": "local", "confirm": "INIT"},
    {"action": "lab-backup", "target": "local"},
    {"action": "check", "target": "local"},
]:
    code, _, raw = req("POST", "/api/action", payload, csrf=csrf)
    assert code == 200, raw
    jid = json.loads(raw)["result"]["job_id"]
    wait_job(jid)

code_sn, _, raw_sn = req("GET", "/api/snapshots?target=local")
assert code_sn == 200, raw_sn
snaps = json.loads(raw_sn)["snapshots"]
assert len(snaps) == 1, snaps
sid = snaps[0]["short_id"]

code_rs, _, raw_rs = req(
    "POST",
    "/api/action",
    {"action": "restore", "target": "local", "snapshot": sid, "confirm": "RESTORE"},
    csrf=csrf,
)
assert code_rs == 200, raw_rs
_, final_st = wait_job(json.loads(raw_rs)["result"]["job_id"])
restores = final_st["backup"]["restores"]
assert len(restores) >= 1, restores
restored_file = pathlib.Path(restores[0]["path"]) / "storage/projects/PRJ001/portal-cad.dwg"
assert hashlib.sha256(restored_file.read_bytes()).hexdigest() == expected_sha
print("PASS: Web Portal HTTP API, RBAC, Samba SMB3, and Restic Backup/Restore verified")
PY

# 7. Restart container and verify auto-start + state persistence
dc restart storage
for _ in {1..30}; do
    if dc exec -T storage test -f /run/samba/smbd.pid && dc exec -T storage pgrep -f storage-portal.py >/dev/null; then
        break
    fi
    sleep 1
done

dc exec -T storage python3 -c '
import base64, http.client, json
auth = "Basic " + base64.b64encode(b"admin:PortalIntegrationTest2026!").decode()
c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
c.request("GET", "/api/state", headers={"Host": "localhost:8080", "Authorization": auth})
r = c.getresponse()
assert r.status == 200
st = json.loads(r.read().decode())
assert any(u["username"] == "designer01" for u in st["users"])
assert len(st["backup"]["local_snapshots"]) == 1
print("PASS: Web Portal auto-start and full state persisted across container restart")
'
