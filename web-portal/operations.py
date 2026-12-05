"""Allowlisted portal operations; no shell interpolation or arbitrary paths."""

import json
import os
import pathlib
import re
import secrets
import subprocess
import tempfile
import threading
import time

LAB = os.getenv("STORAGE_BACKEND") == "local"
_CANDIDATE_ROOT = pathlib.Path(__file__).resolve().parent.parent
ROOT = (
    _CANDIDATE_ROOT
    if (_CANDIDATE_ROOT / "scripts").is_dir()
    else pathlib.Path("/opt/home-storageserver-toolkit")
)
JOBS = {}
LOCK = threading.Lock()

ACTION_LABELS = {
    "lab-init": "Initialize Lab Backup Repository",
    "lab-backup": "Run Lab Restic Backup",
    "snapshots": "List Backup Snapshots",
    "check": "Verify Backup Repository Integrity",
    "restore": "Restore Snapshot to Staging",
    "drive-check": "Check Google Drive Quota",
    "disk-create": "Create ZFS Storage Pool",
    "packages": "Install Server Packages",
    "firewall": "Apply nftables Firewall Rules",
    "samba": "Initialize & Enable Samba",
    "duckdns": "Configure DuckDNS Updater",
    "vpn-init": "Initialize WireGuard VPN",
    "snapshot-setup": "Configure ZFS Snapshot Timer",
    "monitor-setup": "Configure Health Monitoring Timer",
    "cockpit": "Enable Cockpit Service",
    "desktop": "Install XFCE Desktop",
    "teamviewer": "Install XFCE and TeamViewer Host",
    "ups": "Configure NUT UPS Guard",
    "drive-setup": "Initialize Production Drive Backup",
    "vpn-add": "Add WireGuard Peer",
    "vpn-revoke": "Revoke WireGuard Peer",
    "archive": "Copy Project to Cold Archive",
    "verify": "Verify Production Configuration",
    "inventory": "Inspect Disk & ZFS Inventory",
    "vpn-status": "Check WireGuard Peer Status",
}


def backup_env(target):
    env = os.environ.copy()
    if LAB:
        base = pathlib.Path("/lab-backup")
        base.mkdir(mode=0o700, exist_ok=True)
        pathlib.Path("/lab-restore").mkdir(mode=0o700, exist_ok=True)
        env.update(
            RESTIC_PASSWORD_FILE=str(base / "password"),
            RCLONE_CONFIG=str(base / "rclone.conf"),
            RESTIC_REPOSITORY=(
                "rclone:labdrive:storage-backup-lab"
                if target == "drive"
                else str(base / "repository")
            ),
        )
    else:
        env_file = pathlib.Path("/etc/storage-backup/env")
        if not env_file.exists():
            raise ValueError("Backup environment /etc/storage-backup/env not configured yet")
        for line in env_file.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key in (
                "RESTIC_REPOSITORY",
                "RESTIC_PASSWORD_FILE",
                "RCLONE_CONFIG",
            ):
                env[key] = value
    return env


def repo_status():
    if LAB:
        base = pathlib.Path("/lab-backup")
        local_ready = (base / "repository" / "config").is_file() and (
            base / "password"
        ).is_file()
        rclone_conf = base / "rclone.conf"
        drive_configured = (
            rclone_conf.is_file() and "[labdrive]" in rclone_conf.read_text(errors="ignore")
        )
        return {
            "local_initialized": local_ready,
            "drive_oauth_ready": drive_configured,
            "local_repo": "/lab-backup/repository",
            "drive_repo": "rclone:labdrive:storage-backup-lab",
        }
    env_file = pathlib.Path("/etc/storage-backup/env")
    return {
        "production_configured": env_file.is_file(),
        "env_path": str(env_file),
    }


def list_restores():
    base = pathlib.Path("/lab-restore" if LAB else "/var/tmp")
    if not base.is_dir():
        return []
    items = []
    for entry in sorted(base.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not entry.is_dir() or not (
            entry.name.startswith("portal-restore-") or entry.name.startswith("restore.")
        ):
            continue
        try:
            st = entry.stat()
            file_count = sum(1 for _ in entry.rglob("*") if _.is_file())
            items.append(
                {
                    "name": entry.name,
                    "path": str(entry),
                    "modified": time.strftime(
                        "%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)
                    ),
                    "file_count": file_count,
                }
            )
        except OSError:
            continue
        if len(items) >= 15:
            break
    return items


_SNAP_CACHE = {"key": None, "items": []}


def snapshots_list(target="local", force=False):
    if target not in ("local", "drive", ""):
        raise ValueError("Invalid backup target")
    if LAB and target in ("", "local"):
        st = repo_status()
        if not st["local_initialized"]:
            return []
        if not force and _SNAP_CACHE["key"] == "local" and _SNAP_CACHE["items"]:
            return list(_SNAP_CACHE["items"])
    env = backup_env(target or "local")
    res = subprocess.run(
        ["restic", "snapshots", "--no-lock", "--json"],
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=60,
    )
    if res.returncode != 0:
        raise ValueError(
            (res.stderr or res.stdout or "Unable to read repository snapshots").strip()[
                -800:
            ]
        )
    raw = json.loads(res.stdout or "[]")
    parsed = []
    for item in reversed(raw):
        uid = str(item.get("id", ""))
        short_id = str(item.get("short_id") or uid[:8])
        raw_time = str(item.get("time", ""))
        clean_time = raw_time[:19].replace("T", " ") if raw_time else ""
        parsed.append(
            {
                "id": uid,
                "short_id": short_id,
                "time": clean_time,
                "hostname": str(item.get("hostname", "")),
                "paths": list(item.get("paths") or []),
            }
        )
    if LAB and target in ("", "local"):
        _SNAP_CACHE["key"] = "local"
        _SNAP_CACHE["items"] = list(parsed)
    return parsed


def command(args, env=None, data=None):
    result = subprocess.run(
        args,
        env=env,
        input=data,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=7200,
    )
    if result.returncode:
        detail = (result.stdout or "").strip()[-4000:]
        raise RuntimeError(f"Command failed (exit {result.returncode}): {detail}")
    return (result.stdout or "")[-12000:]


def lab_backup_paths():
    candidates = [
        "/storage/projects",
        "/var/lib/toolkit",
        "/var/lib/samba/private",
        "/accounts",
    ]
    existing = [p for p in candidates if pathlib.Path(p).exists()]
    if not existing:
        raise ValueError("No storage paths available to back up")
    return existing


def run_job(action, f):
    def one(k):
        return f.get(k, [""])[0]

    target = one("target")
    if target not in ("local", "drive", ""):
        raise ValueError("Invalid target (choose local or drive)")

    if action == "lab-init":
        if not LAB:
            raise ValueError("Lab repository init is only available in Docker Lab mode")
        if one("confirm") != "INIT":
            raise ValueError("Type INIT in confirmation field to initialize repository")
        eff_target = target or "local"
        env = backup_env(eff_target)
        password = pathlib.Path(env["RESTIC_PASSWORD_FILE"])
        if not password.exists() or password.stat().st_size == 0:
            if password.exists():
                password.unlink()
            fd = os.open(password, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as out:
                out.write(secrets.token_hex(32))
        if eff_target == "drive":
            command(["rclone", "lsd", "labdrive:"], env)
            command(["rclone", "mkdir", "labdrive:storage-backup-lab"], env)
            if command(
                ["rclone", "lsf", "labdrive:storage-backup-lab", "--max-depth", "1"],
                env,
            ).strip():
                raise ValueError(
                    "Remote folder storage-backup-lab is not empty (already initialized)"
                )
        else:
            p = pathlib.Path(env["RESTIC_REPOSITORY"])
            p.mkdir(mode=0o700, parents=True, exist_ok=True)
            if any(p.iterdir()):
                raise ValueError(
                    "Local repository /lab-backup/repository is already initialized"
                )
        return command(["restic", "init"], env)

    if action in ("snapshots", "check", "restore", "lab-backup"):
        eff_target = (target or "local") if LAB else ""
        env = backup_env(eff_target)
        if action == "snapshots":
            out = command(["restic", "snapshots", "--no-lock"], env)
            return out if out.strip() else "No snapshots found in repository."
        if action == "check":
            return command(
                ["restic", "--retry-lock", "30s", "check", "--read-data"], env
            )
        if action == "lab-backup":
            if not LAB:
                raise ValueError("Lab backup action is only available in Docker Lab")
            paths = lab_backup_paths()
            out = command(["restic", "--retry-lock", "30s", "backup", *paths], env)
            _SNAP_CACHE["items"] = []
            return out
        sid = one("snapshot").strip()
        if not re.fullmatch(r"[a-f0-9]{8,64}|latest", sid):
            raise ValueError("Invalid snapshot ID (enter 8–64 hex chars or 'latest')")
        if one("confirm") != "RESTORE":
            raise ValueError("Type RESTORE to confirm staged recovery")
        base = "/lab-restore" if LAB else "/var/tmp"
        pathlib.Path(base).mkdir(mode=0o700, parents=True, exist_ok=True)
        dest = tempfile.mkdtemp(prefix="portal-restore-", dir=base)
        os.chmod(dest, 0o700)
        out = command(
            ["restic", "--retry-lock", "30s", "restore", sid, "--target", dest], env
        )
        return f"{out}\nRestored safely to staging directory: {dest}"

    if action == "drive-check":
        env = backup_env("drive")
        remote = "labdrive:" if LAB else env["RESTIC_REPOSITORY"].split(":")[1] + ":"
        return command(["rclone", "about", remote], env)

    if LAB:
        raise ValueError("This operation requires a production Ubuntu 24.04 host")

    if action == "disk-create":
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "disk_tool", ROOT / "scripts/storage.py"
        )
        disk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(disk)
        kind = one("kind")
        if kind not in ("mirror", "raidz1", "archive"):
            raise ValueError("Invalid pool type")
        pool = "archive" if kind == "archive" else "storage"
        if one("confirm") != "ERASE-" + pool:
            raise ValueError(f"Confirmation must match ERASE-{pool}")
        selected = f.get("disk", [])
        count = {"mirror": 2, "raidz1": 3, "archive": 1}[kind]
        if len(set(selected)) != count or len(selected) != count:
            raise ValueError(f"Pool type '{kind}' requires exactly {count} distinct disk(s)")
        inventory = disk.inventory()
        paths = []
        for serial in selected:
            matches = [d for d in inventory if d.get("serial") == serial]
            if (
                len(matches) != 1
                or not disk.eligible(matches[0])
                or not disk.ids(matches[0])
            ):
                raise ValueError("Selected disk is locked, mounted, or ambiguous")
            paths.append(disk.ids(matches[0])[0])
        if (
            subprocess.run(
                ["zpool", "list", pool],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ).returncode
            == 0
        ):
            raise ValueError(f"ZFS pool '{pool}' already exists")
        for path in paths:
            command(["smartctl", "-H", path])
        fresh = disk.inventory()
        for serial, path in zip(selected, paths):
            matches = [d for d in fresh if d.get("serial") == serial]
            if (
                len(matches) != 1
                or not disk.eligible(matches[0])
                or path not in disk.ids(matches[0])
            ):
                raise ValueError("Disk inventory changed before pool creation")
        result = command(
            [
                "zpool",
                "create",
                "-o",
                "ashift=12",
                "-O",
                "compression=lz4",
                "-O",
                "mountpoint=/" + pool,
                pool,
            ]
            + ([] if kind == "archive" else [kind])
            + paths
        )
        if pool == "storage":
            command(["zpool", "set", "autotrim=on", pool])
            command(
                [
                    "zfs",
                    "create",
                    "-o",
                    "acltype=posixacl",
                    "-o",
                    "xattr=sa",
                    "storage/projects",
                ]
            )
        return result + command(["zpool", "status", pool])

    if action == "packages":
        return command(["bash", str(ROOT / "scripts/packages.sh")])
    if action == "firewall":
        import ipaddress

        lan = str(ipaddress.IPv4Network(one("lan"), strict=False))
        admin = str(ipaddress.IPv4Network(one("admin"), strict=False))
        if one("confirm") != "APPLY" or lan == "0.0.0.0/0" or admin == "0.0.0.0/0":
            raise ValueError("Specify non-wildcard LAN/Admin CIDRs and type APPLY")
        return command(
            ["bash", str(ROOT / "scripts/firewall.sh")],
            data=f"{lan}\n{admin}\nAPPLY\n",
        )
    if action == "samba":
        command(["mountpoint", "-q", "/storage/projects"])
        command(["nft", "list", "table", "inet", "storage_guard"])
        command(["storage-admin", "--init"])
        return command(["systemctl", "enable", "--now", "smbd"])
    if action == "duckdns":
        domain, token = one("domain"), one("token")
        if not re.fullmatch(r"[a-z0-9-]+", domain) or not re.fullmatch(
            r"[a-zA-Z0-9-]+", token
        ):
            raise ValueError("Invalid DuckDNS domain or token format")
        command(["bash", str(ROOT / "duckdns/install.sh")], data=f"{domain}\n{token}\n")
        return "DuckDNS configured; existing credentials are preserved."
    if action == "vpn-init":
        return command(["bash", str(ROOT / "scripts/wireguard.sh")], data="exit\n")
    if action == "snapshot-setup":
        return command(["bash", str(ROOT / "scripts/snapshot.sh")])
    if action == "monitor-setup":
        return command(["bash", str(ROOT / "scripts/monitor.sh")])
    if action == "cockpit":
        return command(["systemctl", "enable", "--now", "cockpit.socket"])
    if action == "desktop":
        return command(["bash", str(ROOT / "scripts/desktop.sh"), "--desktop-only"])
    if action == "teamviewer":
        if one("confirm") != "INSTALL":
            raise ValueError("Explicit INSTALL confirmation required")
        return command(["bash", str(ROOT / "scripts/desktop.sh"), "--teamviewer"])
    if action == "ups":
        if one("confirm") != "USB":
            raise ValueError("Type USB to confirm UPS connection")
        return command(
            ["bash", str(ROOT / "scripts/ups.sh")],
            data="USB\n" + ("ENABLE" if one("shutdown") == "ENABLE" else "skip") + "\n",
        )
    if action == "drive-setup":
        if one("confirm") != "INIT":
            raise ValueError("Type INIT to confirm repository setup")
        remote = one("remote")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", remote):
            raise ValueError("Invalid rclone remote name")
        remotes = command(["rclone", "listremotes"]).splitlines()
        if remote + ":" not in remotes:
            raise ValueError(f"Remote '{remote}:' not found; connect Google Drive first")
        return command(
            ["bash", str(ROOT / "scripts/backup.sh")],
            data=f"2\n{remotes.index(remote + ':') + 1}\nINIT\n",
        )
    if action == "vpn-add":
        name, octet, host = one("peer"), one("octet"), one("hostname")
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name)
            or not octet.isdecimal()
            or not 2 <= int(octet) <= 254
            or not re.fullmatch(r"[a-z0-9-]+\.duckdns\.org", host)
        ):
            raise ValueError(
                "Invalid peer name, tunnel octet (2-254), or DuckDNS hostname"
            )
        return command(
            ["bash", str(ROOT / "scripts/wireguard.sh")],
            data=f"add\n{name}\n{octet}\n{host}\nn\n",
        )
    if action == "vpn-revoke":
        name = one("peer")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}", name) or one("confirm") != "REVOKE":
            raise ValueError("Valid peer name and REVOKE confirmation required")
        return command(
            ["bash", str(ROOT / "scripts/wireguard.sh")], data=f"revoke\n{name}\n"
        )
    if action == "archive":
        p = one("project")
        if (
            not re.fullmatch(r"PRJ[0-9]{3,8}|[a-z0-9]+(?:-[a-z0-9]+)*", p)
            or one("confirm") != "COPY"
        ):
            raise ValueError("Valid project ID and COPY confirmation required")
        return command(["bash", str(ROOT / "scripts/archive.sh")], data=f"{p}\nCOPY\n")
    if action == "verify":
        return command(["bash", str(ROOT / "scripts/verify.sh")])
    if action == "inventory":
        return command(
            ["lsblk", "-o", "NAME,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS"]
        ) + command(["zpool", "status"])
    if action == "vpn-status":
        return command(["wg", "show", "wg0", "peers"]) + command(
            ["wg", "show", "wg0", "latest-handshakes"]
        )
    raise ValueError("Unsupported background operation")


ACTIONS = set(ACTION_LABELS)


def submit(action, fields):
    with LOCK:
        if any(j["status"] in ("Queued", "Running") for j in JOBS.values()):
            raise ValueError("Another background job is currently running. Please wait.")
        if len(JOBS) >= 30:
            JOBS.pop(next(iter(JOBS)))
        jid = secrets.token_hex(4)
        target = fields.get("target", [""])[0]
        JOBS[jid] = {
            "id": jid,
            "action": action,
            "label": ACTION_LABELS.get(action, action),
            "target": target,
            "status": "Queued",
            "output": "",
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "duration_s": 0.0,
        }

    def worker():
        started = time.monotonic()
        with LOCK:
            JOBS[jid]["status"] = "Running"
        try:
            output = run_job(action, fields)
            status = "Completed"
        except Exception as exc:
            output = (
                "Operation failed; inspect local service logs."
                if action == "duckdns"
                else str(exc)
            )
            status = "Failed"
        elapsed = round(time.monotonic() - started, 2)
        with LOCK:
            JOBS[jid].update(status=status, output=output, duration_s=elapsed)

    threading.Thread(target=worker, daemon=True).start()
    return {
        "job_id": jid,
        "message": f"Job #{jid} ({ACTION_LABELS.get(action, action)}) started.",
    }


def jobs():
    with LOCK:
        return [(k, dict(v)) for k, v in reversed(list(JOBS.items()))]
