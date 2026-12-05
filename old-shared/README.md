# Old disk LAN share

Ubuntu Samba LAN read/write share (`[old-disk]`) for an existing legacy drive (`/dev/sda1`, Windows drive `O:`). No formatting or destructive permission changes on disk data.

`server/setup.sh` automatically mounts `/dev/sda1` if unmounted, registers its `UUID` in `/etc/fstab` with `nofail,x-systemd.device-timeout=5s` (so server reboots re-mount automatically and unplugging the legacy drive later never blocks boot), and reloads Samba via `smbcontrol all reload-config` without interrupting active CAD/SMB sessions.

## Server
Run from `old-shared`:
```bash
sudo bash server/setup.sh
sudo bash server/status.sh
```
Do not forward SMB ports to the internet. The `mountpoint` guard prevents stale writes into the root filesystem if the disk is ever detached.

## Windows

### 1. Clients already connected to `Z:` (`STORAGE`)
Open File Explorer to `\\192.168.1.73\old-disk`, or map drive `O:` as the normal desktop user (without `/user:` so Windows reuses the existing authenticated SMB3 session with zero password prompt):
```cmd
net use O: \\192.168.1.73\old-disk /persistent:yes
```

### 2. Standalone LAN clients (without `Z:`)
Run PowerShell as the normal desktop user:
```powershell
powershell -ExecutionPolicy Bypass -File .\client\windows\connect.ps1
```
Windows 11 blocks unauthenticated SMB3 guest logons by default. On a dedicated trusted LAN client without a `[STORAGE]` account, an administrator may explicitly run `Set-SmbClientConfiguration -EnableInsecureGuestLogons $true -RequireSecuritySignature $false -Force` if guest access is required.

## Removal
Run `client/windows/disconnect.ps1`, then `sudo bash server/uninstall.sh` on Ubuntu. Active SMB sessions on other shares remain uninterrupted and no disk data is deleted.
