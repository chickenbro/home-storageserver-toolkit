#!/usr/bin/env python3
import json,subprocess as s,os,pathlib as p
def run(*a): return s.check_output(a,text=True).strip()
def inventory():
 return json.loads(run('lsblk','-J','-b','-o','NAME,PATH,TYPE,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS,RO,RM'))['blockdevices']
def flatten(d):
 yield d
 for c in d.get('children',[]): yield from flatten(c)
def eligible(d):
 if not d.get('serial') or d['type']!='disk' or d['ro'] or d['rm'] or d.get('children'): return False
 if any(x.get('fstype') or any(x.get('mountpoints') or []) for x in flatten(d)): return False
 if list(p.Path('/sys/class/block',d['name'],'holders').iterdir()): return False
 r=s.run(['wipefs','--no-act','--json',d['path']],capture_output=True,text=True,check=True)
 return not json.loads(r.stdout)['signatures']
def ids(d):
 return sorted(str(x) for x in p.Path('/dev/disk/by-id').glob('*') if x.resolve()==p.Path(d['path']).resolve() and '-part' not in x.name)
def main():
 if os.geteuid(): raise SystemExit('root required')
 disks=inventory(); choices={}
 for i,d in enumerate(disks,1):
  ok=eligible(d); print(i,d['path'],d['size'],d['model'],d['serial'],'EMPTY' if ok else 'LOCKED')
  for c in list(flatten(d))[1:]: print('  ',c['path'],c['fstype'],c['mountpoints'])
  if ok and ids(d): choices[str(i)]=d
 kind=input('mirror / raidz1 / archive / cancel: ')
 if kind not in ('mirror','raidz1','archive'):return
 count={'mirror':2,'raidz1':3,'archive':1}[kind]; selected=[choices[input('Disk ID: ')] for _ in range(count)]
 if len({d['path'] for d in selected})!=count:raise SystemExit('Duplicate disk')
 pool='archive' if kind=='archive' else 'storage'; paths=[ids(d)[0] for d in selected]
 if s.run(['zpool','list',pool],stdout=s.DEVNULL,stderr=s.DEVNULL).returncode==0: print('Existing pool: no changes');return
 cmd=['zpool','create','-o','ashift=12','-O','compression=lz4','-O','mountpoint=/'+pool,pool]+([] if kind=='archive' else [kind])+paths
 print('PLAN:',cmd); print([(d['serial'],d['size']) for d in selected]);
 if input('Type ERASE-'+pool+': ')!='ERASE-'+pool:return
 fresh={d['path']:d for d in inventory()}
 for d,path in zip(selected,paths):
  n=fresh[d['path']]
  if not (n['serial']==d['serial'] and n['size']==d['size'] and eligible(n) and path in ids(n)): raise SystemExit('Disk changed; abort')
  s.run(['smartctl','-H',path],check=True)
 s.run(cmd,check=True)
 s.run(['zpool','set','autotrim=on',pool],check=True) if pool=='storage' else None
 if pool=='storage':s.run(['zfs','create','-o','acltype=posixacl','-o','xattr=sa','storage/projects'],check=True)
 s.run(['zpool','status'],check=True)
if __name__=='__main__':main()
