# Windows client setup

## First time (Production VPN)
1. IT supplies this folder and a unique WireGuard `.conf` via a secure channel. Never share keys or commit them to Git.
2. Double-click `install.cmd` and select `1` (`Production`), then approve Administrator UAC. Alternatively run `bash install.sh` from Git Bash on Windows. Installs WireGuard via `winget`; SMB is built into Windows. If `winget` is missing, install Microsoft App Installer or official WireGuard manually.
3. Import the supplied `.conf` into WireGuard. Confirm `AllowedIPs = 10.10.10.1/32`, no DNS override, and no default route (`0.0.0.0/0` or `::/0`). Activate tunnel.
4. Double-click `connect-storage.cmd` as your normal Windows user (do not run elevated), select `1` (`Production VPN`), select project by number (`1` `PRJ...`, `2` `FINANCE`, `3` `LIBRARY`) or enter its ID, choose drive letter (default `Z`), and enter Samba username and password when prompted. Explorer opens the mapped drive.
5. Open/save CAD files locally through the mapped drive. Personal Internet stays direct.

## Daily use & Multiple project shares
- Activate WireGuard, run `connect-storage.cmd` (`1`), and choose your project share.
- To map additional shares (`PRJ002`, `LIBRARY`, `FINANCE`) to different drive letters (`Y:`, `X:`), run `connect-storage.cmd` again: the script automatically detects your existing authenticated SMB session to the storage server and maps the new drive without re-prompting credentials (preventing Windows Error 1219).
- Close CAD files before running `disconnect-storage.cmd` (`1` to disconnect one drive letter, or `2` to disconnect all storage shares) and deactivating VPN. Mapping is non-persistent (`/persistent:no`); no password is stored by the scripts.

## Troubleshooting
Check VPN handshake and `Test-NetConnection 10.10.10.1 -Port 445`. If Windows reports error 1219 from an older stale credential, run `disconnect-storage.cmd` option `2` (`Disconnect all storage shares`) after closing open files and retry with a single Samba identity. If access denied, ask IT to verify your role and project assignment. Verify public IP before/after VPN (`curl.exe -4 https://api.ipify.org`) is unchanged. Never edit `AllowedIPs` to full tunnel.

## Docker Lab on the same PC (No VPN required)
1. Start the lab via `bash docker-lab/lab.sh` menu `1`.
2. Run `install.cmd` and select `2` (`Docker Lab, no VPN required`).
3. Run `connect-storage.cmd`:
   - **Option `3` (`Docker Lab SMB test shell fallback` — Recommended):** Lists shares and users directly from the running lab container by number and opens Samba's `smbclient` shell inside the container without needing host port `445` or VPN.
   - **Option `2` (`Docker Lab native SMB, localhost port 445`):** Start the lab with menu `11` (`docker-lab/windows-compose.yaml`, Compose 2.24.4+) to bind `127.0.0.1:445->445/tcp` on loopback only, then map drives natively in Explorer. Windows `LanmanServer` or Docker Desktop may prevent binding host TCP `445`; do **not** disable Windows services or firewall rules to force it—use Option `3` instead. Never expose lab SMB to LAN or Internet.

## Scope
Windows 10/11, administrator rights needed only for Production WireGuard installation (`install.cmd` option `1`). CAD software/licenses and per-user VPN configuration are not bundled. No private keys or passwords exist in this folder.
