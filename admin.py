#!/usr/bin/env python3
import datetime
import fcntl
import getpass
import json
import os
import pathlib as P
import re
import shutil
import signal
import subprocess as s
import sys
import tempfile
import unicodedata

B = P.Path("/storage/projects")
D = P.Path("/var/lib/toolkit")
C = P.Path("/etc/samba/smb.conf")
local = os.getenv("STORAGE_BACKEND") == "local"
roles = [
    "System Admin",
    "Director",
    "Project Manager",
    "Designer",
    "Viewer",
    "Accountant",
    "Backup Operator",
]
db = {"users": {}, "projects": []}


def call(*a):
    s.run(a, check=True)


def out(*a):
    return s.check_output(a, text=True).strip()


def group(g):
    if s.run(["getent", "group", g], stdout=s.DEVNULL).returncode:
        call("groupadd", g)


def user_exists(u):
    return s.run(["id", "-u", u], stdout=s.DEVNULL, stderr=s.DEVNULL).returncode == 0


def pick(xs, prompt="Select (0 cancel): "):
    if not xs:
        raise ValueError("No items available")
    for i, x in enumerate(xs, 1):
        print(f"{i}. {x}")
    raw = input(prompt).strip()
    if raw == "0":
        raise ValueError("Cancelled")
    n = int(raw)
    if not 1 <= n <= len(xs):
        raise ValueError("Invalid selection")
    return xs[n - 1]


def pick_many(items, prompt="Select multiple (e.g. 3,4,6; 0 cancel): "):
    if not items:
        raise ValueError("No items available")
    for i, item in enumerate(items, 1):
        print(f"{i}. {item}")
    raw = input(prompt).strip()
    if raw == "0":
        raise ValueError("Cancelled")
    if not raw:
        raise ValueError("Invalid selection")
    numbers = [int(x.strip()) for x in raw.split(",")]
    if not numbers or any(n < 1 or n > len(items) for n in numbers):
        raise ValueError("Invalid selection")
    return [items[n - 1] for n in dict.fromkeys(numbers)]


def read_password():
    reader = getpass.getpass if sys.stdin.isatty() else input
    p1 = reader("New SMB password: ")
    p2 = reader("Retype new SMB password: ")
    if not p1:
        raise ValueError("Password cannot be empty")
    if p1 != p2:
        raise ValueError("Passwords do not match")
    return p1


def set_smb_password(u, create=False):
    pw = read_password()
    cmd = ["smbpasswd", "-s", "-a", u] if create else ["smbpasswd", "-s", u]
    s.run(cmd, input=f"{pw}\n{pw}\n", text=True, stdout=s.DEVNULL, check=True)


def mode(u, p):
    r = u["roles"]
    if u.get("disabled"):
        return "none"
    if "Director" in r:
        return "rw"
    if p == "FINANCE":
        return "rw" if "Accountant" in r else "none"
    if p == "LIBRARY":
        return "ro" if set(r) & {"Designer", "Viewer", "Project Manager"} else "none"
    if p not in u["projects"]:
        return "none"
    return (
        "rw"
        if set(r) & {"Designer", "Project Manager"}
        else "ro" if "Viewer" in r else "none"
    )


def gs(p):
    return ["st_" + p.lower() + "_rw", "st_" + p.lower() + "_ro"]


def _extract_old_shared_block():
    if not C.is_file():
        return ""
    try:
        raw = C.read_text(encoding="utf-8", errors="ignore")
        m = re.search(
            r"(^# BEGIN OLD-SHARED\b.*?^# END OLD-SHARED\b[^\n]*)",
            raw,
            flags=re.MULTILINE | re.DOTALL,
        )
        return m.group(1).strip() if m else ""
    except OSError:
        return ""


def render_smb_conf(projects):
    old_shared = _extract_old_shared_block()
    guest_policy = "Bad User" if old_shared else "never"
    text = (
        "[global]\n"
        " server role = standalone server\n"
        " security = user\n"
        f" map to guest = {guest_policy}\n"
        " server min protocol = SMB3_00\n"
        " smb ports = 445\n"
        " access based share enum = yes\n"
        " load printers = no\n"
        " disable spoolss = yes\n"
        "\n[STORAGE]\n"
        " comment = Storage Server Virtual Drive\n"
        f" path = {B}\n"
        " valid users = @st_users\n"
        " read only = no\n"
        " hide unreadable = yes\n"
        " hide dot files = yes\n"
        " inherit acls = yes\n"
        " acl group control = yes\n"
        " dos filemode = yes\n"
        " create mask = 0660\n"
        " force create mode = 0660\n"
        " directory mask = 2770\n"
        " force directory mode = 2770\n"
        " map archive = no\n"
        " guest ok = no\n"
    )
    for p in projects:
        rw, ro = gs(p)
        pmeta = (db.get("project_meta") or {}).get(p) or {}
        pname = (
            str(pmeta.get("name", ""))
            .replace("\r", " ")
            .replace("\n", " ")
            .strip()[:80]
        )
        desc = (
            str(pmeta.get("description", ""))
            .replace("\r", " ")
            .replace("\n", " ")
            .strip()[:120]
        )
        combined_comment = (
            f"{pname} — {desc}"
            if (pname and desc)
            else (pname or desc)
        )[:160]
        comment_line = f" comment = {combined_comment}\n" if combined_comment else ""
        text += (
            f"\n[{p}]\n"
            f"{comment_line}"
            f" path = {B / p}\n"
            f" valid users = @{rw} @{ro}\n"
            f" read only = yes\n"
            f" write list = @{rw}\n"
            f" inherit acls = yes\n"
            f" acl group control = yes\n"
            f" dos filemode = yes\n"
            f" create mask = 0660\n"
            f" force create mode = 0660\n"
            f" directory mask = 2770\n"
            f" force directory mode = 2770\n"
            f" map archive = no\n"
            f" guest ok = no\n"
        )
    if old_shared:
        text += "\n" + old_shared + "\n"
    return text


def apply_project_acl(p):
    rw, ro = gs(p)
    d = str(B / p)
    call("chown", "root:" + rw, d)
    call("chmod", "2770", d)
    call("setfacl", "-m", f"u::rwx,g::rwx,g:{ro}:rx,m::rwx,o::---", d)
    call("setfacl", "-d", "-m", f"u::rwx,g::rwx,g:{ro}:rx,m::rwx,o::---", d)


def repair_project_acl_recursive(p):
    if not (B / p).exists():
        return
    rw, ro = gs(p)
    d = str(B / p)
    call("chown", "root:" + rw, d)
    call("chgrp", "-R", rw, d)
    call(
        "find",
        d,
        "-name",
        ".zfs",
        "-prune",
        "-o",
        "-type",
        "f",
        "-exec",
        "chmod",
        "0660",
        "{}",
        "+",
    )
    call(
        "find",
        d,
        "-name",
        ".zfs",
        "-prune",
        "-o",
        "-type",
        "d",
        "-exec",
        "chmod",
        "2770",
        "{}",
        "+",
    )
    call(
        "find",
        d,
        "-name",
        ".zfs",
        "-prune",
        "-o",
        "-exec",
        "setfacl",
        "-m",
        f"u::rwX,g::rwX,g:{ro}:rX,m::rwX,o::---",
        "{}",
        "+",
    )
    call(
        "find",
        d,
        "-name",
        ".zfs",
        "-prune",
        "-o",
        "-type",
        "d",
        "-exec",
        "setfacl",
        "-d",
        "-m",
        f"u::rwx,g::rwx,g:{ro}:rx,m::rwx,o::---",
        "{}",
        "+",
    )


def save():
    t = D / "tmp"
    t.write_text(json.dumps(db, indent=2) + "\n")
    t.chmod(0o600)
    t.replace(D / "state.json")


def defpersist():
    if P.Path("/accounts").is_dir():
        for n in ["passwd", "group", "shadow", "gshadow"]:
            shutil.copy2("/etc/" + n, "/accounts/" + n)


def refresh_smb_sessions(affected_users):
    if not shutil.which("smbcontrol"):
        return
    s.run(
        ["smbcontrol", "smbd", "reload-config"],
        stdout=s.DEVNULL,
        stderr=s.DEVNULL,
        check=False,
    )
    for sh in ["STORAGE", *db["projects"]]:
        s.run(
            ["smbcontrol", "smbd", "close-share", sh],
            stdout=s.DEVNULL,
            stderr=s.DEVNULL,
            check=False,
        )
    if not affected_users or not shutil.which("smbstatus"):
        return
    master_pid = ""
    pid_file = P.Path("/run/samba/smbd.pid")
    if pid_file.is_file():
        master_pid = pid_file.read_text(errors="ignore").strip()
    res = s.run(
        ["smbstatus", "-j"],
        stdout=s.PIPE,
        stderr=s.DEVNULL,
        text=True,
        check=False,
    )
    if res.returncode == 0 and res.stdout:
        try:
            j = json.loads(res.stdout)
            for sess in (j.get("sessions") or {}).values():
                uname = sess.get("username", "")
                pid = str((sess.get("server_id") or {}).get("pid", "")).strip()
                if uname in affected_users and pid.isdigit() and pid != master_pid:
                    try:
                        os.kill(int(pid), signal.SIGTERM)
                    except OSError:
                        pass
        except ValueError:
            pass


def sync():
    P.Path("/run/samba").mkdir(parents=True, exist_ok=True)
    group("st_users")
    if B.exists():
        call("chown", "root:st_users", str(B))
        call("chmod", "0750", str(B))
    for p in db["projects"]:
        rw, ro = gs(p)
        group(rw)
        group(ro)
        if local:
            (B / p).mkdir(parents=True, exist_ok=True)
        if (B / p).exists():
            apply_project_acl(p)
    changed_users = set()
    for u, x in db["users"].items():
        if not user_exists(u):
            if local:
                call("useradd", "-M", "-s", "/usr/sbin/nologin", u)
            else:
                continue
        is_disabled = bool(x.get("disabled"))
        s.run(
            ["smbpasswd", "-d" if is_disabled else "-e", u],
            stdout=s.DEVNULL,
            stderr=s.DEVNULL,
            check=False,
        )
        current_groups = set(out("id", "-nG", u).split())
        want_base = not is_disabled
        has_base = "st_users" in current_groups
        if want_base and not has_base:
            call("usermod", "-aG", "st_users", u)
            changed_users.add(u)
        elif has_base and not want_base:
            s.run(["gpasswd", "-d", u, "st_users"], stdout=s.DEVNULL, check=True)
            changed_users.add(u)
        for p in db["projects"]:
            for g, m in zip(gs(p), ["rw", "ro"]):
                has = g in current_groups
                want = mode(x, p) == m
                if want and not has:
                    call("usermod", "-aG", g, u)
                    changed_users.add(u)
                if has and not want:
                    s.run(
                        ["gpasswd", "-d", u, g],
                        stdout=s.DEVNULL,
                        check=True,
                    )
                    changed_users.add(u)
    text = render_smb_conf(db["projects"])
    C.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=C.parent, delete=False) as f:
        f.write(text)
        name = f.name
    try:
        s.run(["testparm", "-s", name], stdout=s.DEVNULL, stderr=s.DEVNULL, check=True)
        if C.exists():
            (D / "smb.conf.previous").write_bytes(C.read_bytes())
        os.chmod(name, 0o644)
        os.replace(name, C)
    finally:
        if os.path.exists(name):
            os.unlink(name)
    refresh_smb_sessions(changed_users)
    defpersist()


RESERVED_SLUGS = {
    "storage",
    "global",
    "homes",
    "printers",
    "finance",
    "library",
    "ipc",
    "print",
}


def slugify_project(text):
    s_norm = unicodedata.normalize(
        "NFD", str(text or "").replace("đ", "d").replace("Đ", "d")
    )
    ascii_only = "".join(ch for ch in s_norm if unicodedata.category(ch) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_only.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)[:26].rstrip("-")
    return slug


def resolve_project_input(raw):
    trimmed = raw.strip()
    val = trimmed.upper()
    if val == "0":
        raise ValueError("Cancelled")
    if val == "2" or val == "FINANCE":
        return "FINANCE"
    if val == "3" or val == "LIBRARY":
        return "LIBRARY"
    if val == "1":
        sub = input(
            "Enter project name/slug (e.g. Nam An -> nam-an) or number (0 cancel): "
        ).strip()
        if sub == "0":
            raise ValueError("Cancelled")
        if sub.isdigit() and 1 <= int(sub) <= 99999999:
            return f"PRJ{int(sub):03d}"
        if re.fullmatch(r"(?i)PRJ[0-9]{3,8}", sub):
            return sub.upper()
        return slugify_project(sub)
    if re.fullmatch(r"(?i)PRJ[0-9]{3,8}", trimmed):
        return val
    return slugify_project(trimmed)


def valid_project_id(p):
    if p in ("FINANCE", "LIBRARY") or re.fullmatch(r"PRJ[0-9]{3,8}", p):
        return True
    if p in RESERVED_SLUGS or not (2 <= len(p) <= 26):
        return False
    return bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", p))


def valid_username(u):
    return bool(re.fullmatch(r"[a-z][a-z0-9_]{0,23}", u))


def project():
    print("1. Standard project (PRJ001..PRJ99999999)")
    print("2. FINANCE")
    print("3. LIBRARY")
    raw = input("Select number or Project ID (PRJ001 / FINANCE / LIBRARY; 0 cancel): ")
    p = resolve_project_input(raw)
    if not valid_project_id(p) or p in db["projects"] or (B / p).exists():
        raise ValueError("Invalid or existing project")
    rw, ro = gs(p)
    group(rw)
    group(ro)
    if local:
        (B / p).mkdir(parents=True)
    else:
        call(
            "zfs",
            "create",
            "-o",
            "acltype=posixacl",
            "-o",
            "xattr=sa",
            "storage/projects/" + p,
        )
    apply_project_acl(p)
    db["projects"].append(p)
    save()
    sync()


def user():
    u = input("Username (0 cancel): ").strip()
    if u == "0":
        raise ValueError("Cancelled")
    if not valid_username(u):
        raise ValueError("Invalid username")
    if u in db["users"] or user_exists(u):
        raise ValueError("User already exists")
    r = pick_many(roles)
    call("useradd", "-M", "-s", "/usr/sbin/nologin", u)
    try:
        set_smb_password(u, create=True)
    except Exception:
        s.run(["userdel", u], check=False)
        raise
    db["users"][u] = {"roles": r, "projects": []}
    save()
    sync()


def edit(k, items):
    u = pick(sorted(db["users"]))
    values = pick_many(items)
    a = pick(["Add", "Remove"])
    x = db["users"][u][k]
    for v in values:
        if a == "Add" and v not in x:
            x.append(v)
        if a == "Remove" and v in x:
            x.remove(v)
    save()
    sync()


def disable(on):
    u = pick(sorted(db["users"]))
    call("smbpasswd", "-d" if on else "-e", u)
    db["users"][u]["disabled"] = on
    save()
    sync()
    if on:
        s.run(["pkill", "-u", u, "smbd"], check=False)
    print("Verify active sessions; revoke VPN separately.")


def zaction(snapshot):
    if local:
        raise ValueError("Requires real ZFS")
    p = pick(db["projects"])
    ds = "storage/projects/" + p
    if snapshot:
        stamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
        call("zfs", "snapshot", f"{ds}@manual-{stamp}")
    else:
        presets = ["100G", "500G", "1T", "2T", "none", "Custom"]
        choice = pick(presets)
        q = (
            input("Quota (e.g. 500G, 1T, none): ").strip()
            if choice == "Custom"
            else choice
        )
        if not re.fullmatch(r"[1-9][0-9]*[GMT]|none", q):
            raise ValueError("Invalid quota")
        call("zfs", "set", "quota=" + q, ds)


def project_is_empty(p):
    d = B / p
    if not d.exists():
        return True
    return not any(e.name != ".zfs" for e in d.iterdir())


def remove_empty_project(p):
    if not valid_project_id(p) or p not in db["projects"]:
        raise ValueError(f"Unknown project '{p}'")
    if not project_is_empty(p):
        raise ValueError(f"Cannot delete '{p}': share still contains files or folders")
    if P.Path("/run/samba/smbd.pid").exists():
        s.run(
            ["smbcontrol", "smbd", "close-share", p],
            stdout=s.DEVNULL,
            stderr=s.DEVNULL,
            check=False,
        )
    d = B / p
    if local:
        if d.exists():
            d.rmdir()
    else:
        call("zfs", "destroy", "-r", "storage/projects/" + p)
    db["projects"] = [x for x in db["projects"] if x != p]
    if isinstance(db.get("project_meta"), dict):
        db["project_meta"].pop(p, None)
    for uobj in db["users"].values():
        if p in uobj.get("projects", []):
            uobj["projects"].remove(p)
    save()
    sync()
    if shutil.which("groupdel"):
        for g in gs(p):
            s.run(["groupdel", g], stdout=s.DEVNULL, stderr=s.DEVNULL, check=False)
    defpersist()


def delete_project_interactive():
    p = pick(db["projects"], "Select empty project to delete (0 cancel): ")
    confirm = input(f"Type {p} to confirm deleting empty share: ").strip().upper()
    if confirm != p:
        raise ValueError("Confirmation mismatch")
    remove_empty_project(p)


def list_roles():
    for i, r in enumerate(roles, 1):
        print(f"{i}. {r}")


def list_permissions():
    if not db["users"]:
        print("No users configured.")
        return
    for u in sorted(db["users"]):
        x = db["users"][u]
        perms = {p: mode(x, p) for p in db["projects"]}
        print(u, x, perms)


def main():
    global db
    if os.geteuid():
        raise SystemExit("Root required")
    D.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock = (D / "lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if local:
        B.mkdir(parents=True, exist_ok=True)
    elif (
        out("zfs", "get", "-H", "-o", "value", "mountpoint", "storage/projects")
        != str(B)
        or out("zfs", "get", "-H", "-o", "value", "mounted", "storage/projects")
        != "yes"
    ):
        raise SystemExit("Mount storage/projects first")
    db = (
        json.loads((D / "state.json").read_text())
        if (D / "state.json").exists()
        else {"users": {}, "projects": []}
    )
    if "--init" in sys.argv:
        save()
        sync()
        return
    actions = [
        ("List roles", list_roles),
        ("Create user", user),
        ("Create project", project),
        ("Assign/remove role", lambda: edit("roles", roles)),
        ("Assign/remove project", lambda: edit("projects", db["projects"])),
        ("List users and permissions", list_permissions),
        ("Reset password", lambda: set_smb_password(pick(sorted(db["users"])))),
        ("Disable user", lambda: disable(True)),
        ("Enable user", lambda: disable(False)),
        ("Snapshot", lambda: zaction(True)),
        ("Quota", lambda: zaction(False)),
        ("Health", lambda: (call("df", "-h", str(B)), call("smbstatus"))),
        ("Reconcile", sync),
        ("Delete empty project", delete_project_interactive),
    ]
    while True:
        for i, (n, _) in enumerate(actions, 1):
            print(f"{i}. {n}")
        print("0. Exit")
        try:
            n = int(input("Select (0 exit): ").strip())
            if n == 0:
                return
            if not 1 <= n <= len(actions):
                print("ERROR Invalid selection")
                continue
            name, fn = actions[n - 1]
            fn()
            with (D / "audit.log").open("a") as log:
                log.write(name + " OK\n")
        except (ValueError, OSError, s.CalledProcessError) as e:
            print("ERROR", e)
        except (EOFError, KeyboardInterrupt):
            return


if __name__ == "__main__":
    main()
