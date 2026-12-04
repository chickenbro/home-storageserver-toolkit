#!/usr/bin/env python3
import os, subprocess as s, pathlib as P, json, re, fcntl, tempfile
B=P.Path('/storage/projects'); D=P.Path('/var/lib/toolkit'); C=P.Path('/etc/samba/smb.conf'); local=os.getenv('STORAGE_BACKEND')=='local'
roles=['System Admin','Director','Project Manager','Designer','Viewer','Accountant','Backup Operator']
def call(*a): s.run(a,check=True)
def out(*a): return s.check_output(a,text=True).strip()
def group(g):
 if s.run(['getent','group',g],stdout=s.DEVNULL).returncode: call('groupadd',g)
def pick(xs):
 for i,x in enumerate(xs,1): print(i,x)
 n=int(input('Select (0 cancel): '));
 if not 1<=n<=len(xs): raise ValueError('Cancelled')
 return xs[n-1]
def pick_many(items):
 for i, item in enumerate(items, 1):
  print(i, item)
 raw = input('Select multiple (e.g. 3,4,6; 0 cancel): ').strip()
 if raw == '0': raise ValueError('Cancelled')
 numbers = [int(x.strip()) for x in raw.split(',')]
 if not numbers or any(n < 1 or n > len(items) for n in numbers):
  raise ValueError('Invalid selection')
 return [items[n-1] for n in dict.fromkeys(numbers)]

def mode(u,p):
 r=u['roles']
 if u.get('disabled'): return 'none'
 if 'Director' in r:return 'rw'
 if p=='FINANCE':return 'rw' if 'Accountant' in r else 'none'
 if p=='LIBRARY':return 'ro' if set(r)&{'Designer','Viewer','Project Manager'} else 'none'
 if p not in u['projects']:return 'none'
 return 'rw' if set(r)&{'Designer','Project Manager'} else 'ro' if 'Viewer' in r else 'none'
def gs(p):return ['st_'+p.lower()+'_rw','st_'+p.lower()+'_ro']
def save():
 t=D/'tmp';t.write_text(json.dumps(db,indent=2));t.chmod(0o600);t.replace(D/'state.json')
def sync():
 for p in db['projects']:
  for u,x in db['users'].items():
   for g,m in zip(gs(p),['rw','ro']):
    has=g in out('id','-nG',u).split(); want=mode(x,p)==m
    if want and not has:call('usermod','-aG',g,u)
    if has and not want:call('gpasswd','-d',u,g)
 text='[global]\n server role = standalone server\n security = user\n map to guest = never\n server min protocol = SMB3_00\n smb ports = 445\n access based share enum = yes\n load printers = no\n disable spoolss = yes\n'
 for p in db['projects']:
  rw,ro=gs(p);text+=f'\n[{p}]\n path = {B/p}\n valid users = @{rw} @{ro}\n read only = yes\n write list = @{rw}\n inherit acls = yes\n inherit permissions = yes\n guest ok = no\n'
 with tempfile.NamedTemporaryFile(mode='w',dir=C.parent,delete=False) as f:f.write(text); name=f.name
 try:
  call('testparm','-s',name)
  if C.exists():(D/'smb.conf.previous').write_bytes(C.read_bytes())
  os.chmod(name,0o644);os.replace(name,C)
 finally:
  if os.path.exists(name):os.unlink(name)
 s.run(['smbcontrol','smbd','reload-config'],check=False)
 for p in db['projects']:s.run(['smbcontrol','smbd','close-share',p],check=False)
 defpersist()
def defpersist():
 if P.Path('/accounts').is_dir():
  import shutil
  for n in ['passwd','group','shadow','gshadow']:shutil.copy2('/etc/'+n,'/accounts/'+n)
def project():
 p=input('Project ID (PRJ001 / FINANCE / LIBRARY): ').upper()
 if not re.fullmatch(r'PRJ[0-9]{3,8}|FINANCE|LIBRARY',p) or (B/p).exists():raise ValueError('Invalid or existing project')
 rw,ro=gs(p);group(rw);group(ro)
 if local:(B/p).mkdir()
 else:call('zfs','create','-o','acltype=posixacl','-o','xattr=sa','storage/projects/'+p)
 d=str(B/p);call('chown','root:'+rw,d);call('chmod','2770',d);call('setfacl','-m',f'g:{ro}:rx',d);call('setfacl','-d','-m',f'u::rwx,g::rwx,g:{ro}:rx,o::---',d)
 db['projects'].append(p);save();sync()
def user():
 u=input('Username: ');r=pick_many(roles)
 if not re.fullmatch(r'[a-z][a-z0-9_]{0,23}',u):raise ValueError('Invalid username')
 call('useradd','-M','-s','/usr/sbin/nologin',u)
 try:call('smbpasswd','-a',u)
 except Exception:call('userdel',u);raise
 db['users'][u]={'roles':r,'projects':[]};save();sync()
def edit(k,items):
 u=pick(sorted(db['users']));values=pick_many(items);a=pick(['Add','Remove']);x=db['users'][u][k]
 for v in values:
  if a=='Add' and v not in x:x.append(v)
  if a=='Remove' and v in x:x.remove(v)
 save();sync()
def disable(on):
 u=pick(sorted(db['users']));call('smbpasswd','-d' if on else '-e',u);db['users'][u]['disabled']=on;save();sync();print('Verify active sessions; revoke VPN separately.')
def zaction(snapshot):
 if local:raise ValueError('Requires real ZFS')
 p=pick(db['projects']);ds='storage/projects/'+p
 if snapshot:
  import datetime;call('zfs','snapshot',ds+'@manual-'+datetime.datetime.now().strftime('%Y%m%d%H%M%S'))
 else:
  q=input('Quota (500G, 1T, none): ')
  if not re.fullmatch(r'[1-9][0-9]*[GMT]|none',q):raise ValueError('Invalid quota')
  call('zfs','set','quota='+q,ds)
def main():
 global db
 if os.geteuid():raise SystemExit('Root required')
 D.mkdir(mode=0o700,parents=True,exist_ok=True);lock=(D/'lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 if local:B.mkdir(parents=True,exist_ok=True)
 elif out('zfs','get','-H','-o','value','mountpoint','storage/projects')!=str(B) or out('zfs','get','-H','-o','value','mounted','storage/projects')!='yes':raise SystemExit('Mount storage/projects first')
 db=json.loads((D/'state.json').read_text()) if (D/'state.json').exists() else {'users':{},'projects':[]}
 if '--init' in os.sys.argv:save();sync();return
 actions=[('List roles',lambda:print('\n'.join(roles))),('Create user',user),('Create project',project),('Assign/remove role',lambda:edit('roles',roles)),('Assign/remove project',lambda:edit('projects',db['projects'])),('List users and permissions',lambda:[print(u,x,{p:mode(x,p) for p in db['projects']}) for u,x in db['users'].items()]),('Reset password',lambda:call('smbpasswd',pick(sorted(db['users'])))),('Disable user',lambda:disable(True)),('Enable user',lambda:disable(False)),('Snapshot',lambda:zaction(True)),('Quota',lambda:zaction(False)),('Health',lambda:(call('df','-h',str(B)),call('smbstatus'))),('Reconcile',sync)]
 while True:
  for i,(n,_) in enumerate(actions,1):print(i,n)
  try:
   n=int(input('Select (0 exit): '))
   if n==0:return
   if not 1<=n<=len(actions):continue
   name,fn=actions[n-1];fn();(D/'audit.log').open('a').write(name+' OK\n')
  except (ValueError,OSError,s.CalledProcessError) as e:print('ERROR',e)
  except (EOFError,KeyboardInterrupt):return
if __name__=='__main__':main()
