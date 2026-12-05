# Old disk LAN share

Ubuntu Samba guest read/write share for /dev/sda1; Windows drive O:. No formatting, recursive permission changes or automatic disk mounting. Ensure the existing disk is mounted persistently (prefer UUID in fstab), and user naman has access. Verify disk identity with lsblk before setup.

## Server
Run from old-shared:
```bash
sudo bash server/setup.sh
sudo bash server/status.sh
```
If UFW is active: sudo ufw allow from 192.168.1.0/24 to any port 445 proto tcp.
Do not forward SMB ports to the internet. Guest mapping is a global Samba setting; review its effect on other shares. Anyone in the allowed LAN can modify/delete shared data. The mountpoint guard prevents new connections when the disk is not mounted.

## Windows
Run PowerShell as the normal desktop user:
```powershell
powershell -ExecutionPolicy Bypass -File .\client\windows\connect.ps1
```
Windows 11 may block guest SMB or require signing. Guest SMB does not support signing/encryption. Do not weaken client-wide security automatically; on a dedicated trusted client only, an administrator may explicitly choose Set-SmbClientConfiguration -EnableInsecureGuestLogons $true -Force and, if required, -RequireSecuritySignature $false. Record and restore previous settings afterward. Existing authenticated sessions to the same server can conflict; do not disconnect other shares without checking. Prefer authenticated SMB on general-purpose clients.

## Removal
Run client/windows/disconnect.ps1, then sudo bash server/uninstall.sh on Ubuntu. Global guest mapping and any manually added firewall rules are retained for review. No disk data is deleted.

Scripts require live environment validation.
