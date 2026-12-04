"""Allowlisted portal operations; no shell interpolation or arbitrary paths."""
import json
import os
import pathlib
import re
import secrets
import subprocess
import threading
import time

LAB = os.getenv("STORAGE_BACKEND") == "local"
ROOT = pathlib.Path(__file__).resolve().parent.parent
JOBS = {}
LOCK = threading.Lock()

def backup_env(target):
    env = os.environ.copy()
    if LAB:
        base = pathlib.Path("/lab-backup")
        base.mkdir(mode=0o700, exist_ok=True)
        env.update(RESTIC_PASSWORD_FILE=str(base/"password"), RCLONE_CONFIG=str(base/"rclone.conf"),
                   RESTIC_REPOSITORY="rclone:labdrive:storage-backup-lab" if target=="drive" else str(base/"repository"))
    else:
        for line in pathlib.Path("/etc/storage-backup/env").read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key in ("RESTIC_REPOSITORY","RESTIC_PASSWORD_FILE","RCLONE_CONFIG"):
                env[key]=value
    return env

def command(args, env=None, data=None):
    result=subprocess.run(args,env=env,input=data,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=7200)
    if result.returncode: raise RuntimeError("Command failed (exit %d): %s"%(result.returncode,result.stdout[-4000:]))
    return result.stdout[-12000:]

def run_job(action, f):
    def one(k): return f.get(k,[""])[0]
    target=one("target")
    if target not in ("local","drive",""): raise ValueError("Invalid target")
    if action=="lab-init":
        if not LAB or one("confirm")!="INIT": raise ValueError("Confirmation required")
        env=backup_env(target)
        password=pathlib.Path(env["RESTIC_PASSWORD_FILE"])
        if not password.exists():
            fd=os.open(password,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w") as out: out.write(secrets.token_hex(32))
        if target=="drive":
            command(["rclone","lsd","labdrive:"],env)
            command(["rclone","mkdir","labdrive:storage-backup-lab"],env)
            if command(["rclone","lsf","labdrive:storage-backup-lab","--max-depth","1"],env).strip(): raise ValueError("Remote not empty")
        else:
            p=pathlib.Path(env["RESTIC_REPOSITORY"]);p.mkdir(exist_ok=True)
            if any(p.iterdir()): raise ValueError("Repository not empty")
        return command(["restic","init"],env)
    if action in ("snapshots","check","restore","lab-backup"):
        env=backup_env(target)
        if action=="snapshots": return command(["restic","snapshots"],env)
        if action=="check": return command(["restic","check"],env)
        if action=="lab-backup":
            if not LAB: raise ValueError("Lab only")
            return command(["restic","backup","/storage/projects","/var/lib/toolkit"],env)
        sid=one("snapshot")
        if not re.fullmatch(r"[a-f0-9]{8,64}|latest",sid): raise ValueError("Invalid snapshot")
        if one("confirm")!="RESTORE": raise ValueError("Confirmation required")
        import tempfile
        base="/lab-restore" if LAB else "/var/tmp"
        dest=tempfile.mkdtemp(prefix="portal-restore-",dir=base)
        return command(["restic","restore",sid,"--target",dest],env)+"\nRestored to "+dest
    if action=="drive-check":
        env=backup_env("drive")
        remote="labdrive:" if LAB else env["RESTIC_REPOSITORY"].split(":")[1]+":"
        return command(["rclone","about",remote],env)
    if LAB: raise ValueError("Production only")
    if action=="disk-create":
        import importlib.util
        spec=importlib.util.spec_from_file_location("disk_tool",ROOT/"scripts/storage.py")
        disk=importlib.util.module_from_spec(spec);spec.loader.exec_module(disk)
        kind=one("kind")
        if kind not in ("mirror","raidz1","archive"): raise ValueError("Invalid pool type")
        pool="archive" if kind=="archive" else "storage"
        if one("confirm")!="ERASE-"+pool: raise ValueError("Confirmation required")
        selected=f.get("disk",[])
        count={"mirror":2,"raidz1":3,"archive":1}[kind]
        if len(set(selected))!=count or len(selected)!=count: raise ValueError("Wrong number of disks")
        inventory=disk.inventory()
        paths=[]
        for serial in selected:
            matches=[d for d in inventory if d.get("serial")==serial]
            if len(matches)!=1 or not disk.eligible(matches[0]) or not disk.ids(matches[0]): raise ValueError("Disk locked or ambiguous")
            paths.append(disk.ids(matches[0])[0])
        if subprocess.run(["zpool","list",pool],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0: raise ValueError("Pool already exists")
        for path in paths: command(["smartctl","-H",path])
        fresh=disk.inventory()
        for serial,path in zip(selected,paths):
            matches=[d for d in fresh if d.get("serial")==serial]
            if len(matches)!=1 or not disk.eligible(matches[0]) or path not in disk.ids(matches[0]): raise ValueError("Disk changed")
        result=command(["zpool","create","-o","ashift=12","-O","compression=lz4","-O","mountpoint=/"+pool,pool]+([] if kind=="archive" else [kind])+paths)
        if pool=="storage":
            command(["zpool","set","autotrim=on",pool])
            command(["zfs","create","-o","acltype=posixacl","-o","xattr=sa","storage/projects"])
        return result+command(["zpool","status",pool])
    if action=="packages":
        return command(["bash",str(ROOT/"scripts/packages.sh")])
    if action=="firewall":
        import ipaddress
        lan=str(ipaddress.IPv4Network(one("lan")))
        admin=str(ipaddress.IPv4Network(one("admin")))
        if one("confirm")!="APPLY" or lan=="0.0.0.0/0" or admin=="0.0.0.0/0": raise ValueError("Invalid network or confirmation")
        return command(["bash",str(ROOT/"scripts/firewall.sh")],data=f"{lan}\n{admin}\nAPPLY\n")
    if action=="samba":
        command(["mountpoint","-q","/storage/projects"])
        command(["nft","list","table","inet","storage_guard"])
        command(["storage-admin","--init"])
        return command(["systemctl","enable","--now","smbd"])
    if action=="duckdns":
        domain,token=one("domain"),one("token")
        if not re.fullmatch(r"[a-z0-9-]+",domain) or not re.fullmatch(r"[a-zA-Z0-9-]+",token): raise ValueError("Invalid credentials")
        command(["bash",str(ROOT/"duckdns/install.sh")],data=f"{domain}\n{token}\n")
        return "DuckDNS configured; existing credentials are preserved."
    if action=="vpn-init": return command(["bash",str(ROOT/"scripts/wireguard.sh")],data="exit\n")
    if action=="snapshot-setup": return command(["bash",str(ROOT/"scripts/snapshot.sh")])
    if action=="monitor-setup": return command(["bash",str(ROOT/"scripts/monitor.sh")])
    if action=="cockpit": return command(["systemctl","enable","--now","cockpit.socket"])
    if action=="desktop": return command(["apt-get","install","-y","xfce4","lightdm"])
    if action=="ups":
        if one("confirm")!="USB": raise ValueError("USB confirmation required")
        return command(["bash",str(ROOT/"scripts/ups.sh")],data="USB\n"+("ENABLE" if one("shutdown")=="ENABLE" else "skip")+"\n")
    if action=="drive-setup":
        if one("confirm")!="INIT": raise ValueError("Confirmation required")
        remote=one("remote")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+",remote): raise ValueError("Invalid remote")
        remotes=command(["rclone","listremotes"]).splitlines()
        if remote+":" not in remotes: raise ValueError("Connect Google Drive first")
        return command(["bash",str(ROOT/"scripts/backup.sh")],data=f"2\n{remotes.index(remote+':')+1}\nINIT\n")
    if action=="vpn-add":
        name,octet,host=one("peer"),one("octet"),one("hostname")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",name) or not octet.isdecimal() or not 2<=int(octet)<=254 or not re.fullmatch(r"[a-z0-9-]+\.duckdns\.org",host): raise ValueError("Invalid peer")
        return command(["bash",str(ROOT/"scripts/wireguard.sh")],data=f"add\n{name}\n{octet}\n{host}\nn\n")
    if action=="vpn-revoke":
        name=one("peer")
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,48}",name) or one("confirm")!="REVOKE": raise ValueError("Confirmation required")
        return command(["bash",str(ROOT/"scripts/wireguard.sh")],data=f"revoke\n{name}\n")
    if action=="archive":
        p=one("project")
        if not re.fullmatch(r"PRJ[0-9]{3,8}",p) or one("confirm")!="COPY": raise ValueError("Confirmation required")
        return command(["bash",str(ROOT/"scripts/archive.sh")],data=f"{p}\nCOPY\n")
    if action=="verify": return command(["bash",str(ROOT/"scripts/verify.sh")])
    if action=="inventory": return command(["lsblk","-o","NAME,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS"])+command(["zpool","status"])
    if action=="vpn-status": return command(["wg","show","wg0","peers"])+command(["wg","show","wg0","latest-handshakes"])
    raise ValueError("Unsupported operation")

ACTIONS={"disk-create","packages","firewall","samba","duckdns","vpn-init","snapshot-setup","monitor-setup","cockpit","desktop","ups","drive-setup","lab-init","snapshots","check","restore","lab-backup","drive-check","vpn-add","vpn-revoke","archive","verify","inventory","vpn-status"}

def submit(action, fields):
    with LOCK:
        if any(j["status"] in ("Queued","Running") for j in JOBS.values()): raise ValueError("Another job is running")
        if len(JOBS)>=30: JOBS.pop(next(iter(JOBS)))
        jid=secrets.token_hex(4)
        JOBS[jid]={"action":action,"status":"Queued","output":"","time":time.strftime("%Y-%m-%d %H:%M:%S")}
    def worker():
        with LOCK: JOBS[jid]["status"]="Running"
        try:
            output=run_job(action,fields)
            status="Completed"
        except Exception as exc:
            output="Operation failed; inspect local service logs." if action=="duckdns" else str(exc)
            status="Failed"
        with LOCK: JOBS[jid].update(status=status,output=output)
    threading.Thread(target=worker,daemon=True).start()
    return "Job "+jid+" queued. Refresh Jobs to see result."

def jobs():
    with LOCK: return [(k,dict(v)) for k,v in reversed(list(JOBS.items()))]
