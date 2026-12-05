#!/usr/bin/env python3
"""Local-only interactive storage management portal. No arbitrary shell execution."""

import base64
import datetime
import fcntl
import hmac
import html
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import re
import secrets
import shutil
import socket
import stat
import subprocess
import sys
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

_HERE = pathlib.Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import onboarding as onboardlib  # noqa: E402
import operations as opslib  # noqa: E402

LAB = os.getenv("STORAGE_BACKEND") == "local"
PORT = int(os.environ.get("PORTAL_PORT", "8080"))
STATE = pathlib.Path("/var/lib/toolkit/state.json")
AUDIT_LOG = pathlib.Path("/var/lib/toolkit/audit.log")
PROJECTS_DIR = pathlib.Path("/storage/projects")
WG_CLIENTS_DIR = pathlib.Path("/etc/wireguard/clients")
CLIENT_EXTRAS_DIR = pathlib.Path("/var/lib/toolkit/client-extras")
SECRETS_FILE = pathlib.Path("/var/lib/toolkit/client-secrets.json")
STATIC_DIR = (
    _HERE / "static"
    if (_HERE / "static").is_dir()
    else pathlib.Path("/usr/local/share/storage-portal/static")
)
ADMIN_BIN = (
    pathlib.Path("/usr/local/sbin/storage-admin")
    if pathlib.Path("/usr/local/sbin/storage-admin").exists()
    else _HERE.parent / "admin.py"
)
CSRF = secrets.token_urlsafe(32)
STATIC_ASSETS = {
    "styles.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
}
ROLES = [
    "System Admin",
    "Director",
    "Project Manager",
    "Designer",
    "Viewer",
    "Accountant",
    "Backup Operator",
]

ROLE_POLICY_REFERENCE = [
    {
        "role": "Director",
        "assigned": "rw",
        "unassigned": "rw",
        "finance": "rw",
        "library": "rw",
        "note": "Full Read/Write across all standard projects, FINANCE, and LIBRARY.",
    },
    {
        "role": "Project Manager",
        "assigned": "rw",
        "unassigned": "none",
        "finance": "none",
        "library": "ro",
        "note": "Read/Write on assigned projects; Read-Only on LIBRARY.",
    },
    {
        "role": "Designer",
        "assigned": "rw",
        "unassigned": "none",
        "finance": "none",
        "library": "ro",
        "note": "Read/Write on assigned CAD/design projects; Read-Only on LIBRARY.",
    },
    {
        "role": "Viewer",
        "assigned": "ro",
        "unassigned": "none",
        "finance": "none",
        "library": "ro",
        "note": "Read-Only on assigned projects and LIBRARY.",
    },
    {
        "role": "Accountant",
        "assigned": "none",
        "unassigned": "none",
        "finance": "rw",
        "library": "none",
        "note": "Exclusive Read/Write access to FINANCE share.",
    },
    {
        "role": "System Admin",
        "assigned": "none",
        "unassigned": "none",
        "finance": "none",
        "library": "none",
        "note": "Server/infrastructure administration only; zero implicit SMB file access.",
    },
    {
        "role": "Backup Operator",
        "assigned": "none",
        "unassigned": "none",
        "finance": "none",
        "library": "none",
        "note": "Backup/recovery operations only; zero implicit SMB share access.",
    },
]

_PREV_CPU = None
VN_TZ = datetime.timezone(datetime.timedelta(hours=7))
SESSION_COOKIE_NAME = "storage_portal_session"
SESSION_SECRET = secrets.token_bytes(32)


def today_ddmmyyyy(now=None):
    dt = now.astimezone(VN_TZ) if now else datetime.datetime.now(VN_TZ)
    return dt.strftime("%d%m%Y")


def daily_password(now=None):
    return f"{today_ddmmyyyy(now)}!@#"


def make_session_token(now=None):
    day = today_ddmmyyyy(now)
    sig = hmac.new(
        SESSION_SECRET, f"admin:{day}".encode("utf-8"), "sha256"
    ).hexdigest()
    return f"{day}.{sig}"


def verify_admin_credentials(username, password, now=None):
    if not hmac.compare_digest(str(username or "").strip(), "admin"):
        return False
    return hmac.compare_digest(str(password or ""), daily_password(now))


def get_password():
    return os.environ.get("PORTAL_PASSWORD", "")


def validate_startup():
    if os.geteuid() != 0:
        raise SystemExit("Root required")


def load_admin_module():
    loader = importlib.machinery.SourceFileLoader("storage_admin", str(ADMIN_BIN))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def compute_mode(user_obj, project_id):
    roles = user_obj.get("roles", [])
    if user_obj.get("disabled"):
        return "none"
    if "Director" in roles:
        return "rw"
    if project_id == "FINANCE":
        return "rw" if "Accountant" in roles else "none"
    if project_id == "LIBRARY":
        return (
            "ro"
            if set(roles) & {"Designer", "Viewer", "Project Manager"}
            else "none"
        )
    if project_id not in user_obj.get("projects", []):
        return "none"
    if set(roles) & {"Designer", "Project Manager"}:
        return "rw"
    if "Viewer" in roles:
        return "ro"
    return "none"


def run(args, data=None, check=True):
    result = subprocess.run(
        args,
        input=data,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=120,
    )
    if check and result.returncode:
        detail = (result.stdout or "").strip()[-2000:]
        raise ValueError(f"Command failed: {detail or args[0]}")
    return (result.stdout or "")[-12000:]


def state():
    if STATE.exists():
        try:
            data = json.loads(STATE.read_text())
            if isinstance(data, dict):
                return {
                    "users": dict(data.get("users") or {}),
                    "projects": list(data.get("projects") or []),
                    "project_meta": dict(data.get("project_meta") or {}),
                }
        except (OSError, json.JSONDecodeError):
            pass
    return {"users": {}, "projects": [], "project_meta": {}}


def append_audit(entry):
    try:
        AUDIT_LOG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with AUDIT_LOG.open("a", encoding="utf-8") as handle:
            handle.write(f"[{stamp}] [portal] {entry}\n")
    except OSError:
        pass


def read_audit_tail(limit=40):
    if not AUDIT_LOG.is_file():
        return []
    try:
        lines = [
            ln.strip()
            for ln in AUDIT_LOG.read_text(errors="replace").splitlines()
            if ln.strip()
        ]
        return list(reversed(lines[-limit:]))
    except OSError:
        return []


def next_suggested_prj(projects):
    nums = []
    for p in projects:
        m = re.fullmatch(r"PRJ([0-9]{3,8})", p)
        if m:
            nums.append(int(m.group(1)))
    nxt = (max(nums) + 1) if nums else 1
    return f"PRJ{nxt:03d}"


def share_summary(project_id, users_map, project_meta=None):
    share_path = PROJECTS_DIR / project_id
    meta = (project_meta or {}).get(project_id) or {}
    name = str(meta.get("name") or "").strip()
    description = str(meta.get("description") or "").strip()
    item_count = 0
    total_bytes = 0
    exists = share_path.is_dir()
    if exists:
        try:
            for child in share_path.iterdir():
                item_count += 1
                try:
                    if child.is_file():
                        total_bytes += child.stat().st_size
                    elif child.is_dir():
                        for sub in child.rglob("*"):
                            if sub.is_file():
                                total_bytes += sub.stat().st_size
                except OSError:
                    continue
        except OSError:
            pass
    rw_users = []
    ro_users = []
    for uname in sorted(users_map):
        m = compute_mode(users_map[uname], project_id)
        if m == "rw":
            rw_users.append(uname)
        elif m == "ro":
            ro_users.append(uname)
    kind = (
        "Restricted Finance"
        if project_id == "FINANCE"
        else "Shared Reference Library"
        if project_id == "LIBRARY"
        else "Standard Project"
    )
    return {
        "id": project_id,
        "name": name,
        "kind": kind,
        "description": description,
        "path": str(share_path),
        "exists": exists,
        "item_count": item_count,
        "total_bytes": total_bytes,
        "rw_users": rw_users,
        "ro_users": ro_users,
    }


def inspect_share_details(project_id, subpath=""):
    if not re.fullmatch(
        r"PRJ[0-9]{3,8}|FINANCE|LIBRARY|[a-z0-9]+(?:-[a-z0-9]+)*", project_id or ""
    ):
        raise ValueError("Invalid share identifier")
    db = state()
    if project_id not in db["projects"]:
        raise ValueError(f"Share '{project_id}' does not exist")
    root_path = (PROJECTS_DIR / project_id).resolve()
    clean_sub = (subpath or "").strip("/")
    if clean_sub and (".." in clean_sub.split("/") or "\x00" in clean_sub):
        raise ValueError("Invalid directory path")
    target_path = (root_path / clean_sub).resolve() if clean_sub else root_path
    if not target_path.is_relative_to(root_path):
        raise ValueError("Path escapes share root")
    if target_path.exists() and not target_path.is_dir():
        raise ValueError("Requested path is not a directory")

    entries = []
    if target_path.is_dir():
        for entry in sorted(
            target_path.iterdir(),
            key=lambda p: (not p.is_dir(), p.name.lower()),
        )[:150]:
            try:
                st = entry.lstat()
                entries.append(
                    {
                        "name": entry.name,
                        "type": "dir" if stat.S_ISDIR(st.st_mode) else "file",
                        "size": st.st_size if stat.S_ISREG(st.st_mode) else 0,
                        "mode": stat.filemode(st.st_mode),
                        "modified": datetime.datetime.fromtimestamp(
                            st.st_mtime
                        ).strftime("%Y-%m-%d %H:%M:%S"),
                    }
                )
            except OSError:
                continue
    acl_text = ""
    if target_path.exists() and shutil.which("getfacl"):
        acl_text = run(["getfacl", "-p", str(target_path)], check=False).strip()
    summary = share_summary(project_id, db["users"], db.get("project_meta"))
    summary["subpath"] = clean_sub
    summary["entries"] = entries
    summary["acl"] = acl_text
    return summary


def _read_cpu_sample():
    stat_file = pathlib.Path("/proc/stat")
    if not stat_file.is_file():
        return None
    try:
        first = stat_file.read_text().splitlines()[0].split()
        if first[0] != "cpu":
            return None
        nums = [int(x) for x in first[1:]]
        idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
        return sum(nums), idle
    except (OSError, ValueError, IndexError):
        return None


def sample_cpu_percent():
    global _PREV_CPU
    cur = _read_cpu_sample()
    if cur is None:
        try:
            cores = os.cpu_count() or 1
            return min(100.0, round((os.getloadavg()[0] / cores) * 100.0, 1))
        except OSError:
            return 0.0
    if _PREV_CPU is None:
        _PREV_CPU = cur
        time.sleep(0.03)
        cur = _read_cpu_sample() or cur
    total_d = cur[0] - _PREV_CPU[0]
    idle_d = cur[1] - _PREV_CPU[1]
    _PREV_CPU = cur
    if total_d <= 0:
        return 2.0
    return round(max(0.0, min(100.0, ((total_d - idle_d) / total_d) * 100.0)), 1)


def read_ram_usage():
    meminfo = pathlib.Path("/proc/meminfo")
    if meminfo.is_file():
        vals = {}
        try:
            for ln in meminfo.read_text().splitlines():
                k, _, rest = ln.partition(":")
                parts = rest.strip().split()
                if parts and parts[0].isdigit():
                    vals[k] = int(parts[0]) * 1024
            total = vals.get("MemTotal", 0)
            avail = vals.get("MemAvailable", vals.get("MemFree", 0))
            if total > 0:
                used = max(0, total - avail)
                return {
                    "total": total,
                    "used": used,
                    "percent": round((used / total) * 100.0, 1),
                }
        except OSError:
            pass
    return {"total": 0, "used": 0, "percent": 0.0}


def read_os_and_uptime():
    os_pretty = "Ubuntu 24.04 LTS"
    os_rel = pathlib.Path("/etc/os-release")
    if os_rel.is_file():
        try:
            for ln in os_rel.read_text().splitlines():
                if ln.startswith("PRETTY_NAME="):
                    os_pretty = ln.partition("=")[2].strip().strip('"')
                    break
        except OSError:
            pass
    uptime_human = "Active"
    up_file = pathlib.Path("/proc/uptime")
    if up_file.is_file():
        try:
            secs = int(float(up_file.read_text().split()[0]))
            days, rem = divmod(secs, 86400)
            hours, rem = divmod(rem, 3600)
            mins = rem // 60
            if days > 0:
                uptime_human = f"{days}d {hours}h {mins}m"
            elif hours > 0:
                uptime_human = f"{hours} hours, {mins} mins"
            else:
                uptime_human = f"{max(1, mins)} mins"
        except (OSError, ValueError):
            pass
    return os_pretty, uptime_human


def disk_metrics(path_obj):
    try:
        du = shutil.disk_usage(path_obj if path_obj.exists() else pathlib.Path("/"))
        return {
            "total": du.total,
            "used": du.used,
            "free": du.free,
            "percent": round((du.used / du.total) * 100.0, 1) if du.total else 0.0,
        }
    except OSError:
        return {"total": 0, "used": 0, "free": 0, "percent": 0.0}


def system_metrics(bstatus, has_active_job):
    smbd_running = pathlib.Path("/run/samba/smbd.pid").exists()
    if not smbd_running and shutil.which("pgrep"):
        smbd_running = (
            subprocess.run(
                ["pgrep", "-x", "smbd"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0
        )
    wg_up = pathlib.Path("/sys/class/net/wg0").exists()
    cockpit_up = False
    if not LAB and shutil.which("systemctl"):
        cockpit_up = (
            subprocess.run(
                ["systemctl", "is-active", "--quiet", "cockpit.socket"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0
        )
    bk_ready = (
        bstatus.get("local_initialized") or bstatus.get("drive_oauth_ready")
        if LAB
        else bstatus.get("production_configured")
    )
    services = [
        {
            "name": "Samba (SMB)",
            "status": "Running" if smbd_running else "Stopped",
            "tone": "ok" if smbd_running else "off",
        },
        {
            "name": "WireGuard (VPN)",
            "status": (
                "Running" if wg_up else ("Lab Bypass" if LAB else "Stopped")
            ),
            "tone": "ok" if wg_up else ("info" if LAB else "warn"),
        },
        {
            "name": "Restic (Backup)",
            "status": (
                "Running"
                if has_active_job
                else ("Ready" if bk_ready else "Standby")
            ),
            "tone": "ok" if (has_active_job or bk_ready) else "warn",
        },
        {
            "name": "Cockpit",
            "status": (
                "Running" if cockpit_up else ("Host Only" if LAB else "Stopped")
            ),
            "tone": "ok" if cockpit_up else ("info" if LAB else "warn"),
        },
        {
            "name": "Web Portal",
            "status": "Running",
            "tone": "ok",
        },
    ]

    os_pretty, uptime_human = read_os_and_uptime()
    smb_brief = ""
    if shutil.which("smbstatus"):
        smb_brief = run(["smbstatus", "-b"], check=False).strip()

    pool_label = "storage (Docker Volume)" if LAB else "storage (ZFS)"
    if not LAB and shutil.which("zpool"):
        zp = run(["zpool", "list", "-H", "-o", "name,health"], check=False).strip()
        if zp:
            pool_label = zp.splitlines()[0].replace("\t", " · ")

    return {
        "hostname": socket.gethostname(),
        "os_pretty": os_pretty,
        "uptime_human": uptime_human,
        "environment": "lab" if LAB else "production",
        "smbd_running": smbd_running,
        "cpu_percent": sample_cpu_percent(),
        "cpu_cores": os.cpu_count() or 1,
        "ram": read_ram_usage(),
        "root_disk": disk_metrics(pathlib.Path("/")),
        "disk": disk_metrics(PROJECTS_DIR),
        "pool_label": pool_label,
        "services": services,
        "smb_brief": smb_brief[-3000:],
    }


def production_disks():
    if LAB:
        return []
    try:
        spec = importlib.util.spec_from_file_location(
            "disk_tool", opslib.ROOT / "scripts/storage.py"
        )
        disk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(disk)
        items = []
        for d in disk.inventory():
            if disk.eligible(d) and disk.ids(d):
                items.append(
                    {
                        "serial": str(d["serial"]),
                        "label": f"{d.get('model')} | {d.get('size')} bytes | {d.get('serial')}",
                    }
                )
        return items
    except Exception:
        return []


def _format_age(epoch_sec):
    if not epoch_sec:
        return "Never"
    delta = max(0, int(time.time()) - int(epoch_sec))
    if delta < 60:
        return f"{delta}s ago"
    if delta < 3600:
        return f"{delta // 60}m ago"
    if delta < 86400:
        return f"{delta // 3600}h ago"
    return f"{delta // 86400}d ago"


def vpn_telemetry():
    wg_up = pathlib.Path("/sys/class/net/wg0").exists()
    lab_vpn = os.getenv("LAB_VPN_ENABLED") == "1"
    enabled = wg_up or lab_vpn or (not LAB)
    wg_conf = pathlib.Path("/etc/wireguard/wg0.conf")
    active_file = pathlib.Path("/etc/wireguard/active_client")
    active_peer = "lab-client"
    if active_file.is_file():
        try:
            active_peer = active_file.read_text().strip() or "lab-client"
        except OSError:
            pass

    named_by_pub = {}
    used_octets = {1}
    if wg_conf.is_file():
        try:
            cur_name = None
            cur_pub = None
            cur_ip = None
            for raw in wg_conf.read_text(errors="ignore").splitlines():
                ln = raw.strip()
                if ln.startswith("# BEGIN "):
                    cur_name = ln[len("# BEGIN ") :].strip()
                    cur_pub, cur_ip = None, None
                elif ln.startswith("# END "):
                    if cur_name and cur_pub:
                        named_by_pub[cur_pub] = (cur_name, cur_ip or "")
                    cur_name = None
                elif ln.startswith("PublicKey"):
                    cur_pub = ln.partition("=")[2].strip()
                elif ln.startswith("AllowedIPs"):
                    cur_ip = ln.partition("=")[2].strip()
                    m = re.search(r"10\.10\.10\.([0-9]+)", cur_ip)
                    if m:
                        used_octets.add(int(m.group(1)))
        except OSError:
            pass

    server_pub = ""
    listen_port = 51820
    live_by_pub = {}
    if wg_up and shutil.which("wg"):
        dump = run(["wg", "show", "wg0", "dump"], check=False).splitlines()
        if dump:
            head = dump[0].split("\t")
            if len(head) >= 3:
                server_pub = head[1]
                if head[2].isdigit():
                    listen_port = int(head[2])
            for row in dump[1:]:
                cols = row.split("\t")
                if len(cols) >= 8:
                    pub = cols[0]
                    hs = int(cols[4]) if cols[4].isdigit() else 0
                    rx = int(cols[5]) if cols[5].isdigit() else 0
                    tx = int(cols[6]) if cols[6].isdigit() else 0
                    live_by_pub[pub] = {
                        "endpoint": "" if cols[2] == "(none)" else cols[2],
                        "allowed_ips": cols[3],
                        "handshake_ts": hs,
                        "handshake_age": _format_age(hs),
                        "connected": hs > 0 and (int(time.time()) - hs) < 180,
                        "rx_bytes": rx,
                        "tx_bytes": tx,
                    }
                    m = re.search(r"10\.10\.10\.([0-9]+)", cols[3])
                    if m:
                        used_octets.add(int(m.group(1)))

    all_pubs = list(dict.fromkeys([*named_by_pub.keys(), *live_by_pub.keys()]))
    peers = []
    for pub in all_pubs:
        name, conf_ip = named_by_pub.get(pub, (pub[:10], ""))
        live = live_by_pub.get(pub, {})
        mode_file = pathlib.Path(f"/etc/wireguard/clients/{name}.mode")
        peer_scope = "storage"
        if mode_file.is_file():
            try:
                if mode_file.read_text().strip() == "lan":
                    peer_scope = "lan"
            except OSError:
                pass
        peers.append(
            {
                "name": name,
                "public_key": pub,
                "scope": peer_scope,
                "allowed_ips": live.get("allowed_ips") or conf_ip,
                "endpoint": live.get("endpoint", ""),
                "handshake_age": live.get("handshake_age", "Never"),
                "connected": bool(live.get("connected")),
                "rx_bytes": live.get("rx_bytes", 0),
                "tx_bytes": live.get("tx_bytes", 0),
                "active_in_lab": LAB and name == active_peer,
                "has_conf": pathlib.Path(
                    f"/etc/wireguard/clients/{name}.conf"
                ).is_file(),
            }
        )

    next_octet = next((n for n in range(2, 255) if n not in used_octets), 2)
    default_ep = "127.0.0.1" if LAB else ""
    if not LAB:
        ddns_cred = pathlib.Path("/etc/duckdns/credentials")
        if ddns_cred.is_file():
            try:
                for ln in ddns_cred.read_text(errors="ignore").splitlines():
                    if ln.startswith("DUCKDNS_DOMAIN="):
                        dom = ln.partition("=")[2].strip()
                        if dom:
                            default_ep = f"{dom}.duckdns.org"
                        break
            except OSError:
                pass
    return {
        "enabled": enabled,
        "interface_up": wg_up,
        "server_ip": "10.10.10.1/24",
        "listen_port": listen_port,
        "public_key": server_pub,
        "peers": peers,
        "connected_count": sum(1 for p in peers if p["connected"]),
        "next_octet": next_octet,
        "default_endpoint": default_ep,
    }


def read_vpn_config(peer_name, audit=True):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", peer_name or ""):
        raise ValueError("Invalid peer name")
    conf_file = WG_CLIENTS_DIR / f"{peer_name}.conf"
    if not conf_file.is_file():
        raise ValueError(f"Configuration for '{peer_name}' not found")
    if audit:
        append_audit(f"Exported WireGuard client config for '{peer_name}'")
    return conf_file.read_text(encoding="utf-8")


def render_qr_svg(conf_text):
    if not shutil.which("qrencode"):
        return ""
    res = subprocess.run(
        ["qrencode", "-t", "SVG", "-m", "2", "-o", "-"],
        input=conf_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=10,
    )
    if res.returncode != 0 or not res.stdout:
        return ""
    return res.stdout


def render_qr_data_uri(conf_text):
    svg = render_qr_svg(conf_text)
    if not svg:
        return ""
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def read_client_secrets():
    if not SECRETS_FILE.is_file():
        return {}
    try:
        data = json.loads(SECRETS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_client_secret(username, password):
    SECRETS_FILE.parent.mkdir(parents=True, exist_ok=True)
    secrets_map = read_client_secrets()
    secrets_map[username] = password
    tmp_file = SECRETS_FILE.with_suffix(".tmp")
    fd = os.open(str(tmp_file), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(secrets_map, fh, indent=2)
    os.chmod(tmp_file, 0o600)
    tmp_file.replace(SECRETS_FILE)


def _detect_lan_ip():
    for item in os.environ.get("PORTAL_ALLOWED_HOSTS", "").split(","):
        host = item.strip().partition(":")[0].strip()
        if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+", host) and not host.startswith(
            ("127.", "10.10.10.")
        ):
            return host
    if shutil.which("ip"):
        out = run(["ip", "-4", "route", "get", "1.1.1.1"], check=False)
        m = re.search(r"\bsrc\s+([0-9.]+)", out)
        if m:
            return m.group(1)
    return "127.0.0.1" if LAB else "192.168.1.73"


def build_user_kit_bytes(username, requested_peer=""):
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}", username or ""):
        raise ValueError("Invalid username")
    db = state()
    if username not in db["users"]:
        raise ValueError(f"Unknown user '{username}'")
    uobj = db["users"][username]
    if uobj.get("disabled"):
        raise ValueError(f"Cannot export onboarding kit for disabled user '{username}'")
    saved_pw = read_client_secrets().get(username, "")
    if not saved_pw:
        saved_pw = secrets.token_urlsafe(18)
        run(["smbpasswd", "-s", username], saved_pw + "\n" + saved_pw + "\n")
        save_client_secret(username, saved_pw)

    peer_name = ""
    conf_text = ""
    if requested_peer and requested_peer != "__none__":
        conf_text = read_vpn_config(requested_peer, audit=False)
        peer_name = requested_peer
    elif requested_peer != "__none__" and (WG_CLIENTS_DIR / f"{username}.conf").is_file():
        conf_text = read_vpn_config(username, audit=False)
        peer_name = username

    qr_svg = render_qr_svg(conf_text) if conf_text else ""
    vpn_enabled = pathlib.Path("/etc/wireguard/wg0.conf").is_file() or bool(peer_name)
    server_ip = "10.10.10.1" if (vpn_enabled or not LAB) else "127.0.0.1"
    lan_ip = _detect_lan_ip()

    zip_bytes = onboardlib.build_client_kit_zip(
        username=username,
        password=saved_pw,
        user_record=uobj,
        projects_list=list(db["projects"]),
        project_meta=db.get("project_meta"),
        compute_mode_fn=compute_mode,
        server_ip=server_ip,
        lan_ip=lan_ip,
        peer_name=peer_name,
        conf_text=conf_text,
        qr_svg=qr_svg,
        extras_dir=CLIENT_EXTRAS_DIR,
    )
    append_audit(
        f"Exported client onboarding kit (.zip) for '{username}' (peer={peer_name or 'none'})"
    )
    return zip_bytes


def build_state_payload():
    db = state()
    secrets_map = read_client_secrets()
    projects = list(db["projects"])
    users_list = []
    for uname in sorted(db["users"]):
        uobj = db["users"][uname]
        perms = {p: compute_mode(uobj, p) for p in projects}
        users_list.append(
            {
                "username": uname,
                "roles": list(uobj.get("roles") or []),
                "projects": list(uobj.get("projects") or []),
                "disabled": bool(uobj.get("disabled")),
                "permissions": perms,
                "rw_count": sum(1 for v in perms.values() if v == "rw"),
                "ro_count": sum(1 for v in perms.values() if v == "ro"),
                "has_vpn_peer": (WG_CLIENTS_DIR / f"{uname}.conf").is_file(),
                "has_saved_password": bool(secrets_map.get(uname)),
            }
        )
    project_cards = [
        share_summary(p, db["users"], db.get("project_meta")) for p in projects
    ]
    job_items = [j for _, j in opslib.jobs()]
    has_active_job = any(j["status"] in ("Queued", "Running") for j in job_items)
    bstatus = opslib.repo_status()
    local_snaps = []
    if LAB and bstatus.get("local_initialized") and not has_active_job:
        try:
            local_snaps = opslib.snapshots_list("local", force=False)
        except Exception:
            local_snaps = []
    return {
        "csrf": CSRF,
        "lab": LAB,
        "roles_catalog": ROLES,
        "rbac_reference": ROLE_POLICY_REFERENCE,
        "system": system_metrics(bstatus, has_active_job),
        "vpn": vpn_telemetry(),
        "users": users_list,
        "projects": project_cards,
        "next_prj": next_suggested_prj(projects),
        "backup": {
            "status": bstatus,
            "local_snapshots": local_snaps,
            "restores": opslib.list_restores(),
        },
        "jobs": job_items,
        "has_active_job": has_active_job,
        "audit_log": read_audit_tail(40),
        "eligible_disks": production_disks(),
    }


def normalize_project_code(raw, fallback_name=""):
    admin = load_admin_module()
    candidate = (raw or "").strip() or (fallback_name or "").strip()
    if not candidate:
        raise ValueError("Enter a Project Name or Slug ID (e.g. nam-an)")
    up = candidate.upper()
    if up in ("FINANCE", "LIBRARY"):
        return up
    if candidate.isdigit() and 1 <= int(candidate) <= 99999999:
        return f"PRJ{int(candidate):03d}"
    if re.fullmatch(r"(?i)PRJ[0-9]{3,8}", candidate):
        return up
    return admin.slugify_project(candidate)


def validate_password_strength(pw):
    if not 12 <= len(pw) <= 128 or any(ord(c) < 32 for c in pw):
        raise ValueError("SMB password must be 12–128 printable characters")


def execute(f):
    action = f.get("action", [""])[0]
    lab_vpn_mode = LAB and (
        os.getenv("LAB_VPN_ENABLED") == "1"
        or pathlib.Path("/sys/class/net/wg0").exists()
    )
    if lab_vpn_mode and action in (
        "vpn-up",
        "vpn-add",
        "vpn-revoke",
        "vpn-activate-client",
        "vpn-status",
    ):
        return execute_lab_vpn(action, f)
    if not LAB and action in ("vpn-add", "vpn-revoke", "vpn-set-scope"):
        return execute_prod_vpn(action, f)
    if action in opslib.ACTIONS:
        res = opslib.submit(action, f)
        append_audit(f"{action} -> queued job {res['job_id']}")
        return res
    admin = load_admin_module()
    admin.D.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (admin.D / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError(
                "Storage admin lock is busy (another CLI or portal action is running)"
            ) from exc
        admin.db = state()
        if (
            not LAB
            and admin.out(
                "zfs", "get", "-H", "-o", "value", "mounted", "storage/projects"
            )
            != "yes"
        ):
            raise ValueError("ZFS dataset storage/projects is not mounted")
        return execute_locked(f, admin)


def execute_locked(f, admin):
    def one(k):
        vals = f.get(k, [""])
        return vals[0] if vals else ""

    def many(k):
        vals = f.get(k, [])
        if isinstance(vals, str):
            return [vals] if vals else []
        return [str(v) for v in vals if str(v) != ""]

    action = one("action")
    db = admin.db
    users = sorted(db["users"])
    projects = list(db["projects"])
    user = one("user").strip()

    def ensure_subset(items, allowed, label, allow_empty=False):
        deduped = list(dict.fromkeys(items))
        if not deduped and not allow_empty:
            raise ValueError(f"Select at least one {label}")
        invalid = [x for x in deduped if x not in allowed]
        if invalid:
            raise ValueError(f"Invalid {label}: {', '.join(invalid)}")
        return deduped

    if action in ("user", "create-user"):
        pw = one("password")
        if not pw:
            pw = secrets.token_urlsafe(18)
        else:
            validate_password_strength(pw)
        want_vpn = one("create_vpn") == "1"
        vpn_scope = one("vpn_scope") or "storage"
        vpn_host = one("vpn_hostname")
        vpn_octet = one("vpn_octet")
        if not admin.valid_username(user):
            raise ValueError(
                "Invalid username (use lowercase letters, digits, underscore; start with a-z, max 24 chars)"
            )
        if user in db["users"] or admin.user_exists(user):
            raise ValueError(f"User '{user}' already exists")
        selected_roles = ensure_subset(
            many("values") or many("roles"), ROLES, "role", allow_empty=False
        )
        selected_projects = ensure_subset(
            many("projects"), projects, "project", allow_empty=True
        )
        need_new_vpn = False
        if want_vpn and not (WG_CLIENTS_DIR / f"{user}.conf").is_file():
            vt = vpn_telemetry()
            if vt.get("enabled"):
                vpn_octet = vpn_octet or str(vt["next_octet"])
                vpn_host = vpn_host or vt["default_endpoint"]
                if vpn_scope not in ("storage", "lan"):
                    raise ValueError("Invalid VPN access scope")
                if not vpn_octet.isdecimal() or not 2 <= int(vpn_octet) <= 254:
                    raise ValueError("Tunnel IP octet must be between 2 and 254")
                if LAB:
                    if not re.fullmatch(r"[a-zA-Z0-9.-]{1,128}", vpn_host or "127.0.0.1"):
                        raise ValueError("Invalid VPN endpoint hostname or IP")
                else:
                    if not re.fullmatch(r"[a-z0-9-]+\.duckdns\.org", vpn_host):
                        raise ValueError(
                            "Enter a valid DuckDNS hostname (*.duckdns.org) for the VPN peer"
                        )
                need_new_vpn = True

        if admin.local:
            PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
        admin.call("useradd", "-M", "-s", "/usr/sbin/nologin", user)
        try:
            run(["smbpasswd", "-s", "-a", user], pw + "\n" + pw + "\n")
        except Exception:
            subprocess.run(
                ["userdel", user],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            raise
        admin.db["users"][user] = {
            "roles": selected_roles,
            "projects": selected_projects,
        }
        admin.save()
        admin.sync()
        save_client_secret(user, pw)
        append_audit(
            f"Created user '{user}' roles={selected_roles} projects={selected_projects}"
        )

        peer_ready = ""
        if need_new_vpn:
            vpn_fields = {
                "peer": [user],
                "octet": [vpn_octet],
                "hostname": [vpn_host or "127.0.0.1"],
                "scope": [vpn_scope],
            }
            if LAB:
                execute_lab_vpn("vpn-add", vpn_fields)
            else:
                execute_prod_vpn("vpn-add", vpn_fields)
            peer_ready = user
        elif (WG_CLIENTS_DIR / f"{user}.conf").is_file():
            peer_ready = user

        msg = (
            f"User '{user}' created with Samba access and WireGuard VPN profile."
            if peer_ready
            else f"User '{user}' created and synced with Samba."
        )
        return {"message": msg, "user": user, "peer": peer_ready}

    if action == "update-user":
        if user not in db["users"]:
            raise ValueError(f"Unknown user '{user}'")
        selected_roles = ensure_subset(
            many("roles") or many("values"), ROLES, "role", allow_empty=False
        )
        selected_projects = ensure_subset(
            many("projects"), projects, "project", allow_empty=True
        )
        admin.db["users"][user]["roles"] = selected_roles
        admin.db["users"][user]["projects"] = selected_projects
        admin.save()
        admin.sync()
        append_audit(
            f"Updated access for '{user}' roles={selected_roles} projects={selected_projects}"
        )
        return {"message": f"Updated roles and project access for '{user}'."}

    if action == "password":
        pw = one("password")
        if user not in db["users"]:
            raise ValueError(f"Unknown user '{user}'")
        validate_password_strength(pw)
        run(["smbpasswd", "-s", user], pw + "\n" + pw + "\n")
        if db["users"][user].get("disabled"):
            subprocess.run(
                ["smbpasswd", "-d", user],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        save_client_secret(user, pw)
        append_audit(f"Reset SMB password for '{user}'")
        return {"message": f"SMB password updated for '{user}'."}

    if action == "project":
        pname = re.sub(r"[\x00-\x1f\x7f]+", " ", one("name")).strip()[:80]
        p = normalize_project_code(one("project"), pname)
        desc = re.sub(r"[\x00-\x1f\x7f]+", " ", one("description")).strip()[:160]
        if not admin.valid_project_id(p):
            raise ValueError(
                "Invalid project slug (use 2–26 lowercase letters/digits/hyphens, e.g. nam-an, FINANCE, or LIBRARY)"
            )
        if p in projects or (admin.B / p).exists():
            raise ValueError(f"Project share '{p}' already exists")
        rw, ro = admin.gs(p)
        admin.group(rw)
        admin.group(ro)
        if admin.local:
            (admin.B / p).mkdir(parents=True)
        else:
            admin.call(
                "zfs",
                "create",
                "-o",
                "acltype=posixacl",
                "-o",
                "xattr=sa",
                "storage/projects/" + p,
            )
        admin.apply_project_acl(p)
        admin.db["projects"].append(p)
        admin.db.setdefault("project_meta", {})
        if pname or desc:
            meta_entry = {}
            if pname:
                meta_entry["name"] = pname
            if desc:
                meta_entry["description"] = desc
            admin.db["project_meta"][p] = meta_entry
        admin.save()
        admin.sync()
        label_extra = pname or desc
        append_audit(
            f"Created project share '{p}'"
            + (f" ({label_extra})" if label_extra else "")
        )
        return {"message": f"Share '{p}' created with POSIX ACLs and SMB3 config."}

    if action == "update-project":
        p = one("project").strip()
        if not admin.valid_project_id(p) or p not in projects:
            raise ValueError(f"Unknown project share '{p}'")
        pname = re.sub(r"[\x00-\x1f\x7f]+", " ", one("name")).strip()[:80]
        desc = re.sub(r"[\x00-\x1f\x7f]+", " ", one("description")).strip()[:160]
        admin.db.setdefault("project_meta", {})
        if pname or desc:
            meta_entry = {}
            if pname:
                meta_entry["name"] = pname
            if desc:
                meta_entry["description"] = desc
            admin.db["project_meta"][p] = meta_entry
        else:
            admin.db["project_meta"].pop(p, None)
        admin.save()
        admin.sync()
        append_audit(f"Updated project metadata for '{p}'")
        return {"message": f"Updated project info for '{p}'."}

    if action == "delete-project":
        p = one("project").strip()
        if not admin.valid_project_id(p) or p not in projects:
            raise ValueError(f"Unknown project share '{p}'")
        if one("confirm").strip() != p:
            raise ValueError(f"Confirmation must match '{p}'")
        share_dir = admin.B / p
        if share_dir.exists():
            items = [e.name for e in share_dir.iterdir() if e.name != ".zfs"]
            if items:
                raise ValueError(
                    f"Cannot delete '{p}': share is not empty ({len(items)} item(s) present)"
                )
        admin.remove_empty_project(p)
        append_audit(f"Deleted empty project share '{p}'")
        return {"message": f"Deleted empty share '{p}' and removed SMB/POSIX groups."}

    if action in ("roles", "projects", "status"):
        if user not in users:
            raise ValueError(f"Unknown user '{user}'")
        change = one("change")
        if action == "status":
            if change not in ("Disable", "Enable"):
                raise ValueError("Invalid status action (choose Disable or Enable)")
            on = change == "Disable"
            admin.call("smbpasswd", "-d" if on else "-e", user)
            admin.db["users"][user]["disabled"] = on
            admin.save()
            admin.sync()
            if on:
                subprocess.run(
                    ["pkill", "-u", user, "smbd"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            append_audit(f"{change}d user '{user}'")
            state_word = (
                "disabled (active SMB sessions closed)" if on else "re-enabled"
            )
            return {"message": f"User '{user}' {state_word}."}
        if change not in ("Add", "Remove"):
            raise ValueError("Invalid change mode (choose Add or Remove)")
        allowed = ROLES if action == "roles" else projects
        chosen = ensure_subset(many("values"), allowed, action[:-1], allow_empty=False)
        if action == "roles" and change == "Remove":
            remaining = [r for r in db["users"][user]["roles"] if r not in chosen]
            if not remaining:
                raise ValueError(
                    "User must retain at least one role (use Disable to suspend access)"
                )
        cur = admin.db["users"][user][action]
        for v in chosen:
            if change == "Add" and v not in cur:
                cur.append(v)
            if change == "Remove" and v in cur:
                cur.remove(v)
        admin.save()
        admin.sync()
        append_audit(f"{change} {action} {chosen} for '{user}'")
        return {"message": f"Updated {action} for '{user}'."}

    if action == "reconcile":
        admin.sync()
        if hasattr(admin, "repair_project_acl_recursive"):
            for p in projects:
                admin.repair_project_acl_recursive(p)
        append_audit("Reconciled POSIX groups, recursive ACLs, and smb.conf")
        return {
            "message": "Reconciled Linux groups, recursive Read/Write ACLs, and Samba configuration."
        }

    if action == "fix-permissions":
        p = one("project").strip()
        if not admin.valid_project_id(p) or p not in projects:
            raise ValueError(f"Unknown project share '{p}'")
        admin.sync()
        if hasattr(admin, "repair_project_acl_recursive"):
            admin.repair_project_acl_recursive(p)
        append_audit(f"Repaired recursive Read/Write POSIX ACLs on '{p}'")
        return {"message": f"Repaired recursive Read/Write permissions across '{p}'."}

    if action == "permissions":
        matrix = {
            u: {p: admin.mode(x, p) for p in projects}
            for u, x in sorted(db["users"].items())
        }
        return {
            "message": "Computed effective RBAC permission matrix.",
            "output": json.dumps(matrix, indent=2),
        }

    if action == "health":
        df_out = run(["df", "-h", str(PROJECTS_DIR)], check=False)
        smb_out = (
            run(["smbstatus"], check=False)
            if shutil.which("smbstatus")
            else "smbstatus unavailable"
        )
        combined = f"=== Disk Usage (/storage/projects) ===\n{df_out}\n=== Samba SMB Status ===\n{smb_out}"
        return {
            "message": "Collected live system health diagnostics.",
            "output": combined,
        }

    if action == "backup" and not LAB:
        out = run(["systemctl", "start", "--no-block", "storage-backup.service"])
        append_audit("Triggered storage-backup.service")
        return {"message": "Production backup service triggered.", "output": out}

    if action == "backup-status" and not LAB:
        out = run(
            ["journalctl", "-u", "storage-backup.service", "-n", "40", "--no-pager"],
            check=False,
        )
        return {"message": "Fetched storage-backup.service logs.", "output": out}

    raise ValueError(f"Unsupported operation '{action}'")


def execute_lab_vpn(action, f):
    def one(k):
        vals = f.get(k, [""])
        return vals[0].strip() if vals else ""

    if action == "vpn-up":
        out = run(["/usr/local/sbin/lab-vpn", "up"])
        append_audit("Started Docker Lab WireGuard interface wg0")
        return {"message": "WireGuard wg0 (10.10.10.1/24) is active.", "output": out}
    if action == "vpn-status":
        out = run(["/usr/local/sbin/lab-vpn", "status"])
        return {"message": "Collected live WireGuard status.", "output": out}
    if action == "vpn-add":
        name = one("peer")
        octet = one("octet")
        host = one("hostname") or "127.0.0.1"
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name):
            raise ValueError("Invalid peer name (letters, digits, _ or -)")
        if not octet.isdecimal() or not 2 <= int(octet) <= 254:
            raise ValueError("Tunnel IP octet must be between 2 and 254")
        if not re.fullmatch(r"[a-zA-Z0-9.-]{1,128}", host):
            raise ValueError("Invalid endpoint hostname or IP")
        out = run(["/usr/local/sbin/lab-vpn", "add", name, octet, host])
        append_audit(f"Added WireGuard peer '{name}' (10.10.10.{int(octet)}/32)")
        return {"message": out.strip() or f"Added VPN peer '{name}'."}
    if action == "vpn-revoke":
        name = one("peer")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name):
            raise ValueError("Invalid peer name")
        if one("confirm") != "REVOKE":
            raise ValueError("Type REVOKE to confirm peer removal")
        out = run(["/usr/local/sbin/lab-vpn", "revoke", name])
        append_audit(f"Revoked WireGuard peer '{name}'")
        return {"message": out.strip() or f"Revoked VPN peer '{name}'."}
    if action == "vpn-activate-client":
        name = one("peer")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name):
            raise ValueError("Invalid peer name")
        conf = pathlib.Path(f"/etc/wireguard/clients/{name}.conf")
        if not conf.is_file():
            raise ValueError(f"Peer '{name}' config not found")
        pathlib.Path("/etc/wireguard/active_client").write_text(name + "\n")
        append_audit(f"Switched Docker vpn-client container to peer '{name}'")
        return {
            "message": f"Switched vpn-client container to '{name}' (handshaking within 2s)."
        }
    raise ValueError(f"Unsupported VPN action '{action}'")


def _detect_lan_cidr():
    cidr_file = pathlib.Path("/etc/wireguard/lan_cidr")
    if cidr_file.is_file():
        val = cidr_file.read_text(errors="ignore").strip()
        if val:
            return val
    nft_file = pathlib.Path("/etc/nftables.d/storage.nft")
    if nft_file.is_file():
        for ln in nft_file.read_text(errors="ignore").splitlines():
            if "tcp dport 445 accept" in ln and "ip saddr" in ln:
                parts = ln.split()
                if "saddr" in parts:
                    return parts[parts.index("saddr") + 1]
    return ""


def _admin_vpn_ips():
    ips = set()
    clients_dir = pathlib.Path("/etc/wireguard/clients")
    if not clients_dir.is_dir():
        return ips
    for mf in clients_dir.glob("*.mode"):
        try:
            if mf.read_text().strip() != "lan":
                continue
            cf = clients_dir / f"{mf.stem}.conf"
            if cf.is_file():
                for ln in cf.read_text(errors="ignore").splitlines():
                    if ln.startswith("Address = "):
                        ips.add(ln.partition(" = ")[2].split("/")[0].strip())
        except OSError:
            continue
    return ips


def execute_prod_vpn(action, f):
    def one(k):
        vals = f.get(k, [""])
        return vals[0].strip() if vals else ""

    if action == "vpn-add":
        name, octet, host = one("peer"), one("octet"), one("hostname")
        scope = one("scope") or "storage"
        if scope not in ("storage", "lan"):
            raise ValueError("Invalid VPN access scope")
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name)
            or not octet.isdecimal()
            or not 2 <= int(octet) <= 254
            or not re.fullmatch(r"[a-z0-9-]+\.duckdns\.org", host)
        ):
            raise ValueError(
                "Invalid peer name, tunnel octet (2–254), or DuckDNS hostname (*.duckdns.org)"
            )
        if pathlib.Path(f"/etc/wireguard/clients/{name}.conf").exists():
            raise ValueError(f"Peer '{name}' already exists")
        cmd_mode = "add-lan" if scope == "lan" else "add"
        run(
            ["bash", str(opslib.ROOT / "scripts/wireguard.sh")],
            data=f"{cmd_mode}\n{name}\n{octet}\n{host}\nn\n",
        )
        append_audit(
            f"Added WireGuard peer '{name}' (10.10.10.{int(octet)}/32, scope={scope})"
        )
        return {
            "message": f"Created {'Admin LAN' if scope == 'lan' else 'Storage-only'} peer '{name}' (10.10.10.{int(octet)}/32)."
        }

    if action == "vpn-set-scope":
        name = one("peer")
        scope = one("scope")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name) or scope not in (
            "storage",
            "lan",
        ):
            raise ValueError("Invalid peer or scope")
        cf = pathlib.Path(f"/etc/wireguard/clients/{name}.conf")
        mf = pathlib.Path(f"/etc/wireguard/clients/{name}.mode")
        if not cf.is_file():
            raise ValueError(f"Peer '{name}' config not found")
        lan_cidr = _detect_lan_cidr()
        if scope == "lan" and not lan_cidr:
            raise ValueError("LAN CIDR not found in /etc/nftables.d/storage.nft")
        new_allowed = f"10.10.10.1/32, {lan_cidr}" if scope == "lan" else "10.10.10.1/32"
        vip = ""
        updated_lines = []
        for ln in cf.read_text(encoding="utf-8").splitlines():
            if ln.startswith("Address = "):
                vip = ln.partition(" = ")[2].split("/")[0].strip()
            if ln.startswith("AllowedIPs = "):
                updated_lines.append(f"AllowedIPs = {new_allowed}")
            else:
                updated_lines.append(ln)
        cf.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
        mf.write_text(scope + "\n", encoding="utf-8")
        if vip and shutil.which("nft"):
            nft_op = "add" if scope == "lan" else "delete"
            subprocess.run(
                [
                    "nft",
                    nft_op,
                    "element",
                    "inet",
                    "storage_guard",
                    "admin_vpn",
                    f"{{ {vip} }}",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        append_audit(f"Updated WireGuard peer '{name}' scope to '{scope}'")
        return {
            "message": f"Updated '{name}' to {'Admin Full LAN' if scope == 'lan' else 'Storage-Only'}. Re-scan QR or re-import .conf on device to apply new routes."
        }

    if action == "vpn-revoke":
        name = one("peer")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name):
            raise ValueError("Invalid peer name")
        if one("confirm") != "REVOKE":
            raise ValueError("Type REVOKE to confirm peer removal")
        run(
            ["bash", str(opslib.ROOT / "scripts/wireguard.sh")],
            data=f"revoke\n{name}\n",
        )
        append_audit(f"Revoked WireGuard peer '{name}'")
        return {"message": f"Revoked WireGuard peer '{name}'."}
    raise ValueError(f"Unsupported VPN action '{action}'")


def esc(value):
    return html.escape(str(value), quote=True)


def page(message="", is_error=False):
    payload = build_state_payload()
    boot_json = json.dumps(payload).replace("</", "<\\/")
    banner_html = (
        f'<div class="banner {"error" if is_error else ""}">{esc(message)}</div>'
        if message
        else ""
    )
    noscript_rows = "".join(
        f"<tr><td>{esc(u['username'])}</td><td>{esc(', '.join(u['roles']))}</td><td>{esc(', '.join(u['projects']))}</td><td>{'Disabled' if u['disabled'] else 'Active'}</td></tr>"
        for u in payload["users"]
    )
    noscript_html = (
        f'<noscript><div class="card" style="margin-bottom:16px">'
        f"<h2>JavaScript Disabled — Form Fallback</h2>"
        f"<table><tr><th>User</th><th>Roles</th><th>Projects</th><th>Status</th></tr>{noscript_rows}</table>"
        f'<form method="post" style="margin-top:12px"><input type="hidden" name="csrf" value="{CSRF}">'
        f'<input type="hidden" name="action" value="project"><input name="project" placeholder="PRJ001" required>'
        f'<button type="submit" class="btn">Create Share</button></form></div></noscript>'
    )
    template = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    return (
        template.replace("{{SERVER_BANNER}}", banner_html)
        .replace("{{NOSCRIPT_FALLBACK}}", noscript_html)
        .replace("{{BOOT_JSON}}", boot_json)
    )


def parse_json_or_form(content_type, raw_bytes):
    text = raw_bytes.decode("utf-8")
    if "application/json" in (content_type or ""):
        obj = json.loads(text)
        if not isinstance(obj, dict):
            raise ValueError("JSON body must be an object")
        normalized = {}
        for k, v in obj.items():
            if isinstance(v, list):
                normalized[k] = [str(item) for item in v]
            elif v is None:
                normalized[k] = [""]
            else:
                normalized[k] = [str(v)]
        return normalized
    return parse_qs(text, keep_blank_values=False)


def login_page(error_msg=""):
    host = esc(socket.gethostname())
    err_html = (
        f'<div class="banner error" style="margin-bottom:16px">{esc(error_msg)}</div>'
        if error_msg
        else ""
    )
    return f"""<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Sign In — Storage Server Manager</title>
  <link rel="stylesheet" href="/static/styles.css">
</head>
<body style="min-height:100vh;display:flex;align-items:center;justify-content:center;padding:20px;background:radial-gradient(circle at 50% 0%,#172554 0%,#0b1120 58%)">
  <div class="card" style="width:100%;max-width:410px;padding:30px 28px;box-shadow:0 24px 54px rgba(0,0,0,0.48)">
    <div style="display:flex;flex-direction:column;align-items:center;text-align:center;margin-bottom:24px">
      <div class="brand-logo" style="width:48px;height:48px;border-radius:13px;margin-bottom:12px">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <ellipse cx="12" cy="5" rx="9" ry="3"></ellipse>
          <path d="M3 5v14c0 1.66 4.03 3 9 3s9-1.34 9-3V5"></path>
          <path d="M3 12c0 1.66 4.03 3 9 3s9-1.34 9-3"></path>
        </svg>
      </div>
      <h1 style="margin:0;font-size:20px;font-weight:700;color:#ffffff">Storage Server Manager</h1>
      <div style="margin-top:5px;font-size:12.5px;color:var(--text-secondary)">
        Host: <span class="mono" style="color:#cbd5e1">{host}</span> • Administrator Sign In
      </div>
    </div>
    {err_html}
    <form method="post" action="/login" style="display:flex;flex-direction:column;gap:14px">
      <div class="field">
        <label for="lg-user">Username</label>
        <input id="lg-user" name="username" value="admin" autocomplete="username" required>
      </div>
      <div class="field">
        <label for="lg-pass">Password</label>
        <input id="lg-pass" name="password" type="password" placeholder="•••••••••••" autocomplete="current-password" autofocus required>
      </div>
      <button type="submit" class="btn" style="width:100%;justify-content:center;padding:10px 16px;margin-top:4px;font-size:14px">
        Sign In
      </button>
    </form>
  </div>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def authorized(self):
        raw_cookie = self.headers.get("Cookie", "")
        if raw_cookie:
            try:
                jar = SimpleCookie()
                jar.load(raw_cookie)
                morsel = jar.get(SESSION_COOKIE_NAME)
                if morsel and hmac.compare_digest(morsel.value, make_session_token()):
                    return True
            except Exception:
                pass
        auth_hdr = self.headers.get("Authorization", "")
        if auth_hdr.startswith("Basic "):
            expected = (
                "Basic "
                + base64.b64encode(("admin:" + daily_password()).encode("utf-8")).decode("ascii")
            )
            return hmac.compare_digest(auth_hdr, expected)
        return False

    def _security_headers(self, content_type, status, extra_headers=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; img-src 'self' data:; form-action 'self'; "
            "frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra_headers:
            for hk, hv in extra_headers:
                self.send_header(hk, hv)
        self.end_headers()

    def respond_bytes(self, content_type, raw_bytes, status=200, extra_headers=None):
        self._security_headers(content_type, status, extra_headers=extra_headers)
        self.wfile.write(raw_bytes)

    def respond_html(self, body, status=200, extra_headers=None):
        self.respond_bytes(
            "text/html; charset=utf-8",
            body.encode("utf-8"),
            status,
            extra_headers=extra_headers,
        )

    def respond_redirect(self, location, extra_headers=None):
        hdrs = [("Location", location)]
        if extra_headers:
            hdrs.extend(extra_headers)
        self._security_headers("text/html; charset=utf-8", 303, extra_headers=hdrs)

    def respond_json(self, payload, status=200):
        self.respond_bytes(
            "application/json; charset=utf-8",
            json.dumps(payload).encode("utf-8"),
            status,
        )

    def allowed_hosts(self):
        port = getattr(self.server, "server_port", PORT)
        hosts = {
            f"localhost:{port}",
            f"127.0.0.1:{port}",
            f"10.10.10.1:{port}",
            "localhost:8080",
            "127.0.0.1:8080",
            "10.10.10.1:8080",
        }
        extra = os.environ.get("PORTAL_ALLOWED_HOSTS", "")
        for item in extra.split(","):
            val = item.strip()
            if val:
                hosts.add(val if ":" in val else f"{val}:{port}")
        return hosts

    def allowed_client_ip(self):
        import ipaddress

        try:
            addr = ipaddress.ip_address(self.client_address[0])
            if addr in ipaddress.ip_network("10.10.10.0/24"):
                return str(addr) in _admin_vpn_ips()
            return addr.is_loopback or addr.is_private
        except ValueError:
            return False

    def allowed_network_and_host(self, want_json=False):
        if not self.allowed_client_ip():
            if want_json:
                self.respond_json({"ok": False, "error": "Forbidden network"}, 403)
            else:
                self.respond_html("Forbidden network", 403)
            return False
        if self.headers.get("Host") not in self.allowed_hosts():
            if want_json:
                self.respond_json({"ok": False, "error": "Invalid host header"}, 403)
            else:
                self.respond_html("Invalid host", 403)
            return False
        return True

    def allowed(self, want_json=False):
        if not self.allowed_network_and_host(want_json=want_json):
            return False
        if not self.authorized():
            if want_json:
                self.respond_json(
                    {"ok": False, "error": "Authentication required"}, 401
                )
            else:
                self.respond_html(login_page(), 401)
            return False
        return True

    def do_GET(self):
        parsed = urlparse(self.path)
        want_json = parsed.path.startswith("/api/")
        if parsed.path == "/static/styles.css":
            if not self.allowed_network_and_host(want_json=False):
                return
            css_file = STATIC_DIR / "styles.css"
            if css_file.is_file():
                self.respond_bytes("text/css; charset=utf-8", css_file.read_bytes(), 200)
            else:
                self.respond_html("Not found", 404)
            return
        if parsed.path == "/login":
            if not self.allowed_network_and_host(want_json=False):
                return
            if self.authorized():
                self.respond_redirect("/")
            else:
                self.respond_html(login_page(), 200)
            return
        if parsed.path == "/logout":
            if not self.allowed_network_and_host(want_json=False):
                return
            clear_cookie = (
                f"{SESSION_COOKIE_NAME}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"
            )
            self.respond_redirect("/login", extra_headers=[("Set-Cookie", clear_cookie)])
            return
        if not self.allowed(want_json=want_json):
            return
        if parsed.path == "/":
            self.respond_html(page())
            return
        if parsed.path.startswith("/static/"):
            asset_name = parsed.path[len("/static/") :]
            ctype = STATIC_ASSETS.get(asset_name)
            asset_file = STATIC_DIR / asset_name
            if ctype and asset_file.is_file():
                self.respond_bytes(ctype, asset_file.read_bytes(), 200)
            else:
                self.respond_html("Not found", 404)
            return
        if parsed.path == "/api/state":
            self.respond_json(build_state_payload())
            return
        if parsed.path == "/api/share":
            qs = parse_qs(parsed.query)
            name = qs.get("name", [""])[0]
            sub = qs.get("path", [""])[0]
            try:
                self.respond_json(
                    {"ok": True, "share": inspect_share_details(name, sub)}
                )
            except ValueError as exc:
                self.respond_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path == "/api/vpn-config":
            qs = parse_qs(parsed.query)
            peer = qs.get("peer", [""])[0]
            want_download = qs.get("download", [""])[0] == "1"
            try:
                conf_text = read_vpn_config(peer)
                if want_download:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header(
                        "Content-Disposition", f'attachment; filename="{peer}.conf"'
                    )
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(conf_text.encode("utf-8"))
                else:
                    self.respond_json(
                        {
                            "ok": True,
                            "peer": peer,
                            "config": conf_text,
                            "qr_data_uri": render_qr_data_uri(conf_text),
                        }
                    )
            except ValueError as exc:
                self.respond_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path == "/api/client-kit":
            qs = parse_qs(parsed.query)
            uname = qs.get("user", [""])[0].strip()
            peer = qs.get("peer", [""])[0].strip()
            try:
                zip_bytes = build_user_kit_bytes(uname, peer)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header(
                    "Content-Disposition",
                    f'attachment; filename="{uname}-storage-kit.zip"',
                )
                self.send_header("Content-Length", str(len(zip_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(zip_bytes)
            except ValueError as exc:
                self.respond_json({"ok": False, "error": str(exc)}, 400)
            return
        if parsed.path == "/api/snapshots":
            qs = parse_qs(parsed.query)
            target = qs.get("target", ["local"])[0]
            try:
                snaps = opslib.snapshots_list(target, force=True)
                self.respond_json({"ok": True, "snapshots": snaps})
            except Exception as exc:
                self.respond_json({"ok": False, "error": str(exc)}, 400)
            return
        if want_json:
            self.respond_json({"ok": False, "error": "Not found"}, 404)
        else:
            self.respond_html("Not found", 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/login":
            if not self.allowed_network_and_host(want_json=False):
                return
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 < n <= 4096:
                    raise ValueError("Invalid login request")
                fields = parse_qs(
                    self.rfile.read(n).decode("utf-8"), keep_blank_values=True
                )
                uname = fields.get("username", [""])[0].strip()
                pw = fields.get("password", [""])[0]
                if verify_admin_credentials(uname, pw):
                    token = make_session_token()
                    cookie = f"{SESSION_COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax"
                    append_audit("Administrator signed in via web login")
                    self.respond_redirect("/", extra_headers=[("Set-Cookie", cookie)])
                else:
                    append_audit(f"Failed web login attempt for '{uname or 'unknown'}'")
                    self.respond_html(
                        login_page("Sai tài khoản hoặc mật khẩu hôm nay. Vui lòng thử lại!"),
                        401,
                    )
            except Exception:
                self.respond_html(login_page("Yêu cầu đăng nhập không hợp lệ."), 400)
            return
        if parsed.path == "/logout":
            if not self.allowed_network_and_host(want_json=False):
                return
            clear_cookie = (
                f"{SESSION_COOKIE_NAME}=; Max-Age=0; Path=/; HttpOnly; SameSite=Lax"
            )
            self.respond_redirect("/login", extra_headers=[("Set-Cookie", clear_cookie)])
            return
        is_api = parsed.path == "/api/action"
        if not self.allowed(want_json=is_api):
            return
        if parsed.path not in ("/", "/api/action"):
            if is_api:
                self.respond_json({"ok": False, "error": "Not found"}, 404)
            else:
                self.respond_html("Not found", 404)
            return
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= 32768:
                raise ValueError("Invalid request body size")
            raw = self.rfile.read(n)
            fields = parse_json_or_form(self.headers.get("Content-Type", ""), raw)
            token = self.headers.get("X-CSRF-Token") or fields.get("csrf", [""])[0]
            if not hmac.compare_digest(token, CSRF):
                if is_api:
                    self.respond_json({"ok": False, "error": "Invalid CSRF token"}, 403)
                else:
                    self.respond_html("Invalid CSRF", 403)
                return
            result = execute(fields)
            msg = (
                result.get("message", "Operation completed.")
                if isinstance(result, dict)
                else str(result)
            )
            if is_api:
                self.respond_json(
                    {
                        "ok": True,
                        "message": msg,
                        "result": result,
                        "state": build_state_payload(),
                    }
                )
            else:
                extra = (
                    "\n" + result["output"]
                    if isinstance(result, dict) and result.get("output")
                    else ""
                )
                self.respond_html(page(msg + extra, is_error=False))
        except ValueError as exc:
            if is_api:
                self.respond_json({"ok": False, "error": str(exc)}, 400)
            else:
                self.respond_html(page(str(exc), is_error=True), 400)
        except Exception:
            err_msg = "Internal operation error. Verify service state and logs."
            if is_api:
                self.respond_json({"ok": False, "error": err_msg}, 500)
            else:
                self.respond_html(page(err_msg, is_error=True), 500)


def main():
    validate_startup()
    default_bind = "0.0.0.0" if LAB else "127.0.0.1"
    bind_host = os.environ.get("PORTAL_BIND", default_bind).strip() or default_bind
    ThreadingHTTPServer((bind_host, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
