# Windows client setup

## First time
1. IT supplies this folder and a unique WireGuard .conf via a secure channel. Never share keys or commit them to Git.
2. Double-click install.cmd (administrator approval required). Alternatively run bash install.sh from existing Git Bash. Installs WireGuard via winget; SMB is built into Windows. If winget is missing, install Microsoft App Installer or official WireGuard manually.
3. Import the supplied .conf into WireGuard. Confirm AllowedIPs = 10.10.10.1/32, no DNS override, no default route. Activate tunnel.
4. Double-click connect-storage.cmd as your normal Windows user, choose project and drive letter, enter Samba username and password when prompted. Explorer opens the mapped drive. Do not run this script elevated.
5. Open/save CAD files locally through the mapped drive. Personal Internet stays direct.

## Daily use
Activate WireGuard, run connect-storage.cmd, choose project. Close CAD files before disconnect-storage.cmd and deactivating VPN. Mapping is nonpersistent; no password is written by the scripts. Windows may retain session credentials until disconnected. For multiple projects use different drive letters with the same Samba identity.

## Troubleshooting
Check VPN handshake and Test-NetConnection 10.10.10.1 -Port 445. If Windows reports error 1219, close files and disconnect existing mappings to the same server before retrying; do not delete unrelated mappings. If access denied, ask IT to assign the project. Verify public IP before/after VPN is unchanged. Do not edit AllowedIPs to full tunnel.

## Scope
Windows 10/11, administrator needed only for installation. CAD software/licenses and per-user VPN configuration are not bundled. No private keys or passwords in this folder. Windows integration testing pending.

## Docker Lab on the same Windows PC
Run docker-lab/lab.sh menu 1. Run install.cmd and select 2 (Docker Lab), then connect-storage.cmd option 3. This runs Samba's smbclient inside the lab container using the supplied SMB credentials, without VPN. Files in the test shell are container-local, not Windows files. Docker access is for lab administrators only.
For native Explorer mapping, optionally start lab menu 11 (Compose 2.24.4+ required). This publishes TCP445 on loopback only, replacing port 1445. Then connect-storage.cmd option 2 maps the share. Windows Server service or Docker Desktop may prevent binding TCP445; do not disable Windows security/services to force it. Use option 3 instead. Never expose lab SMB to LAN/Internet. Production uses option 1 and the original VPN route check. Windows tests pending.
