#!/usr/bin/env python3
"""Local-only management portal. No arbitrary shell execution."""
import base64
import operations as opslib
import fcntl
import importlib.machinery
import importlib.util
from unittest.mock import patch
import hmac
import html
import json
import os
import pathlib
import re
import secrets
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

LAB = os.getenv("STORAGE_BACKEND") == "local"
STATE = pathlib.Path("/var/lib/toolkit/state.json")
PASSWORD = os.environ.get("PORTAL_PASSWORD", "")
CSRF = secrets.token_urlsafe(32)
ROLES = ["System Admin", "Director", "Project Manager", "Designer", "Viewer", "Accountant", "Backup Operator"]
if len(PASSWORD) < 16:
    raise SystemExit("Set PORTAL_PASSWORD (at least 16 characters)")
if os.geteuid() != 0:
    raise SystemExit("Root required")

def run(args, data=None):
    result = subprocess.run(args, input=data, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=120)
    if result.returncode:
        raise ValueError("Operation failed: " + result.stdout[-2000:])
    return result.stdout[-12000:]

def state():
    return json.loads(STATE.read_text()) if STATE.exists() else {"users": {}, "projects": []}

def esc(value):
    return html.escape(str(value), quote=True)

def select(name, values, multiple=False):
    return '<select name="'+name+'" '+('multiple size="5"' if multiple else '')+' required>'+''.join(
        '<option value="'+esc(v)+'">'+esc(v)+'</option>' for v in values)+'</select>'

def form(action, fields, label):
    return '<form method="post"><input type="hidden" name="csrf" value="'+CSRF+'"><input type="hidden" name="action" value="'+action+'">'+fields+'<button>'+label+'</button></form>'

def page(message=""):
    db=state()
    users=sorted(db["users"])
    projects=db["projects"]
    rows=''.join('<tr><td>'+esc(u)+'</td><td>'+esc(", ".join(x["roles"]))+'</td><td>'+esc(", ".join(x["projects"]))+'</td><td>'+('Disabled' if x.get("disabled") else 'Active')+'</td></tr>' for u,x in sorted(db["users"].items()))
    edit=''
    if users:
        edit=form("roles",select("user",users)+select("values",ROLES,True)+select("change",["Add","Remove"]),"Update roles")
        if projects:
            edit+=form("projects",select("user",users)+select("values",projects,True)+select("change",["Add","Remove"]),"Update projects")
        edit+=form("status",select("user",users)+select("change",["Disable","Enable"]),"Update status")
    if users:
        edit+=form("password",select("user",users)+'<input type="password" name="password" placeholder="New password" required>',"Reset password")
    ops=form("health","","System health")+form("permissions","","Effective permissions")
    if not LAB:
        ops+=form("backup","","Start backup")+form("backup-status","","Backup status")
    else:
        ops+='<p>Google OAuth: connect using Docker Lab menu 9; backup and restore below.</p>'
    target=select("target",["local","drive"]) if LAB else ""
    backup=form("snapshots",target,"List snapshots")+form("check",target,"Check repository")+form("restore",target+'<input name="snapshot" placeholder="Snapshot ID or latest" required><input name="confirm" placeholder="Type RESTORE" required>',"Restore to staging")
    if LAB:
        backup+=form("lab-init",target+'<input name="confirm" placeholder="Type INIT" required>',"Initialize lab repository")+form("lab-backup",target,"Backup now")
    backup+=form("drive-check","","Google Drive connection / quota")
    setup='<p>Initial disk selection, firewall, Google OAuth and UPS configuration remain in setup.sh on the trusted console.</p>'
    vpn='<p>VPN provisioning requires a real Ubuntu host.</p>'
    if not LAB:
        setup='<p>Run steps in order on a dedicated server. Wait for each job to complete.</p>'+form("packages","","1. Install packages")
        try:
            spec=importlib.util.spec_from_file_location("disk_tool",opslib.ROOT/"scripts/storage.py")
            disk=importlib.util.module_from_spec(spec);spec.loader.exec_module(disk)
            options=[]
            for d in disk.inventory():
                if disk.eligible(d) and disk.ids(d):
                    options.append('<option value="'+esc(d["serial"])+'">'+esc(str(d["model"])+" | "+str(d["size"])+" bytes | "+d["serial"])+'</option>')
            setup+=form("disk-create",select("kind",["mirror","raidz1","archive"])+'<select name="disk" multiple required>'+''.join(options)+'</select><input name="confirm" placeholder="ERASE-storage or ERASE-archive" required>',"2. Create pool")
        except Exception:
            setup+='<p>Disk selection unavailable; install packages first.</p>'
        setup+=form("firewall",'<input name="lan" placeholder="LAN CIDR" required><input name="admin" placeholder="Admin CIDR" required><input name="confirm" placeholder="Type APPLY" required>',"3. Firewall")
        setup+=form("samba","","4. Samba")+form("duckdns",'<input name="domain" placeholder="DuckDNS subdomain" required><input name="token" type="password" placeholder="Token" required>',"5. DuckDNS")+form("vpn-init","","6. WireGuard")+form("snapshot-setup","","7. Snapshots")
        setup+=form("drive-setup",'<input name="remote" placeholder="Existing rclone remote" required><input name="confirm" placeholder="Type INIT" required>',"8. Configure backup")
        setup+=form("cockpit","","9. Cockpit")+form("monitor-setup","","10. Monitoring")+form("desktop","","11. Desktop")+form("ups",'<input name="confirm" placeholder="Type USB" required><input name="shutdown" placeholder="ENABLE or skip">',"12. UPS")
        setup+=form("inventory","","Disk inventory")+form("verify","","Verify configuration")
        vpn=form("vpn-status","","Peer status")+form("vpn-add",'<input name="peer" placeholder="Client name" required><input name="octet" type="number" min="2" max="254" required><input name="hostname" placeholder="name.duckdns.org" required>',"Add peer")+form("vpn-revoke",'<input name="peer" placeholder="Client name" required><input name="confirm" placeholder="Type REVOKE" required>',"Revoke peer")
        ops+=form("archive",'<input name="project" placeholder="PRJ001" required><input name="confirm" placeholder="Type COPY (project offline)" required>',"Copy to archive")
    jobrows=''.join('<details><summary>'+esc(k+" | "+j["action"]+" | "+j["status"]+" | "+j["time"])+'</summary><pre>'+esc(j["output"])+'</pre></details>' for k,j in opslib.jobs())
    extra='<section id="setup"><h2>Setup</h2>'+setup+'</section><section id="vpn"><h2>VPN</h2>'+vpn+'</section><section id="backup"><h2>Backup & Restore</h2>'+backup+'</section><section id="jobs"><h2>Jobs</h2><a href="/#jobs">Refresh jobs</a>'+jobrows+'</section>'
    return """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Storage Portal</title><style>
    *{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#172334;font:15px system-ui}header{background:#15263c;color:white;padding:22px 5%}main{max-width:1150px;margin:auto;padding:24px}nav a{color:#dbeafe;margin-right:18px}section{background:white;border:1px solid #dce4ed;border-radius:12px;padding:22px;margin-bottom:18px}h2{margin-top:0}form{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}input,select,button{font:inherit;padding:10px;border:1px solid #b8c5d4;border-radius:6px}button{background:#145b9c;color:white;cursor:pointer}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:10px;border-bottom:1px solid #e2e8f0}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eaf0f6;padding:14px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:16px}</style></head><body><header><h1>Storage Management</h1><nav><a href="#users">Users</a><a href="#projects">Projects</a><a href="#operations">Operations</a><a href="#setup">Setup</a><a href="#vpn">VPN</a><a href="#backup">Backup</a><a href="#jobs">Jobs</a></nav></header><main>"""+(
    '<section><h2>Result</h2><pre>'+esc(message)+'</pre></section>' if message else '')+'<div class="cards"><section><h2>'+str(len(users))+' Users</h2></section><section><h2>'+str(len(projects))+' Projects</h2></section><section><h2>'+('Docker Lab' if LAB else 'Production')+'</h2></section></div><section id="users"><h2>Users & roles</h2><table><tr><th>User</th><th>Roles</th><th>Projects</th><th>Status</th></tr>'+rows+'</table>'+form("user",'<input name="user" placeholder="Username" required><input name="password" type="password" placeholder="SMB password" required>'+select("values",ROLES,True),"Create user")+edit+'</section><section id="projects"><h2>Projects</h2><p>'+esc(", ".join(projects))+'</p>'+form("project",'<input name="project" placeholder="PRJ001" required>',"Create project")+'</section><section id="operations"><h2>Operations</h2>'+ops+'</section>'+extra+'</main></body></html>'

def execute(f):
    action=f.get("action",[""])[0]
    if action in opslib.ACTIONS:
        return opslib.submit(action,f)
    loader = importlib.machinery.SourceFileLoader('storage_admin', '/usr/local/sbin/storage-admin')
    spec = importlib.util.spec_from_loader(loader.name, loader)
    admin = importlib.util.module_from_spec(spec)
    loader.exec_module(admin)
    with (admin.D / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        admin.db = state()
        if not LAB and admin.out('zfs','get','-H','-o','value','mounted','storage/projects') != 'yes':
            raise ValueError('Storage not mounted')
        return execute_locked(f, admin)

def execute_locked(f, admin):
    def one(k):
        return f.get(k, [""])[0]
    action=one("action")
    db=state()
    users=sorted(db["users"])
    projects=db["projects"]
    user=one("user")
    def indices(values, allowed):
        if not values or any(v not in allowed for v in values):
            raise ValueError("Invalid selection")
        return ",".join(str(allowed.index(v)+1) for v in dict.fromkeys(values))
    lines=[]
    if action=="user":
        pw=one("password")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}",user) or user in users or not 12<=len(pw)<=128 or any(ord(c)<32 for c in pw):
            raise ValueError("Invalid username or password (12–128 characters)")
        values=f.get("values",[])
        indices(values,ROLES)
        admin.call("useradd","-M","-s","/usr/sbin/nologin",user)
        try:
            run(["smbpasswd","-s","-a",user],pw+"\n"+pw+"\n")
        except Exception:
            admin.call("userdel",user)
            raise
        admin.db["users"][user]={"roles":list(dict.fromkeys(values)),"projects":[]}
        admin.save()
        admin.sync()
        return "User created."
    elif action=="password":
        pw=one("password")
        if user not in users or not 12<=len(pw)<=128 or any(ord(c)<32 for c in pw):
            raise ValueError("Invalid user or password")
        run(["smbpasswd","-s",user],pw+"\n"+pw+"\n")
        return "Password reset."
    elif action=="project":
        p=one("project").upper()
        if not re.fullmatch(r"PRJ[0-9]{3,8}|FINANCE|LIBRARY",p) or p in projects:
            raise ValueError("Invalid or existing project")
        lines=["3",p,"0"]
    elif action in ("roles","projects","status"):
        if user not in users: raise ValueError("Unknown user")
        idx=str(users.index(user)+1)
        change=one("change")
        if action=="status":
            if change not in ("Disable","Enable"): raise ValueError("Invalid status")
            lines=["8" if change=="Disable" else "9",idx,"0"]
        else:
            if change not in ("Add","Remove"): raise ValueError("Invalid change")
            lines=["4" if action=="roles" else "5",idx,indices(f.get("values",[]),ROLES if action=="roles" else projects),"1" if change=="Add" else "2","0"]
    elif action=="permissions": lines=["6","0"]
    elif action=="health": return run(["df","-h","/storage/projects"])+run(["smbstatus"])
    elif action=="backup" and not LAB: return run(["systemctl","start","--no-block","storage-backup.service"])+"Backup requested."
    elif action=="backup-status" and not LAB: return run(["journalctl","-u","storage-backup.service","-n","30","--no-pager"])
    else: raise ValueError("Unsupported operation")
    if action=="permissions":
        return json.dumps({u:{p:admin.mode(x,p) for p in projects} for u,x in db["users"].items()},indent=2)
    with patch("builtins.input",side_effect=lines[1:-1]):
        if action=="project": admin.project()
        elif action=="roles": admin.edit("roles",ROLES)
        elif action=="projects": admin.edit("projects",projects)
        elif action=="status": admin.disable(change=="Disable")
    return "Operation completed."

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def authorized(self):
        expected="Basic "+base64.b64encode(("admin:"+PASSWORD).encode()).decode()
        return hmac.compare_digest(self.headers.get("Authorization",""),expected)
    def respond(self, body, status=200):
        self.send_response(status)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options","nosniff")
        if status==401: self.send_header("WWW-Authenticate",'Basic realm="Storage Portal"')
        self.end_headers()
        self.wfile.write(body.encode())
    def allowed(self):
        if self.headers.get("Host") not in ("localhost:8080","127.0.0.1:8080"):
            self.respond("Invalid host",403); return False
        if not self.authorized(): self.respond("Authentication required",401); return False
        return True
    def do_GET(self):
        if self.allowed(): self.respond(page())
    def do_POST(self):
        if not self.allowed(): return
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=16384: raise ValueError("Invalid request size")
            f=parse_qs(self.rfile.read(n).decode())
            if not hmac.compare_digest(f.get("csrf",[""])[0],CSRF): self.respond("Invalid CSRF",403); return
            self.respond(page(execute(f)))
        except Exception as e:
            self.respond(page("Operation failed. Check input and server logs."),400)

if __name__=="__main__":
    ThreadingHTTPServer(("0.0.0.0" if LAB else "127.0.0.1",8080),Handler).serve_forever()
