# Production Deployment & Validation Report (`naman-storage`)

- **Deployment Date:** 2026-12-04
- **Target Host:** `naman-storage` (Gigabyte Z790M AORUS ELITE AX, x86_64, 32 GiB RAM)
- **Operating System:** Ubuntu 24.04.5 LTS (`Linux 6.8.0-151-generic`)
- **Toolkit Repository Path:** `/opt/home-storageserver-toolkit` (`main` branch)

---

## 1. Hardware & Storage Verification (Read-Only Preserved)

| Component | Device / Identifier | Configuration | Status |
|---|---|---|---|
| **OS Boot Drive** | `/dev/nvme0n1` (`KINGSTON SNV3S500G`, 465.8 GiB) | EFI + `/boot` + LVM `ubuntu--vg-ubuntu--lv` (`/`, `ext4`) | **ONLINE (Locked from Storage Wizard)** |
| **Active Storage Pool (`storage`)** | `mirror-0`: 2 × 1.82 TiB `KIOXIA-EXCERIA PLUS G4 SSD` (`5FDKS057Z2V1`, `5FDKS07CZ2V1`) | ZFS Mirror, `ashift=12`, `autotrim=on`, `compression=lz4`, `0` R/W/CKSUM errors | **ONLINE (`1.76 TiB` free)** |
| **Projects Dataset (`storage/projects`)** | Mounted at `/storage/projects` (`PRJ001`, `PRJ002`, `FINANCE`, `LIBRARY`) | `acltype=posix`, `xattr=sa`, Samba `0660/2770` collaborative masks | **PASS** |
| **Cold Archive HDD (`archive`)** | Physical HDD temporarily disconnected | Cleanly skipped in `snapshot.sh`, `verify.sh`, and `backup-run.sh` | **SKIPPED (Hardware Not Attached)** |
| **USB HID UPS (`nut`)** | Verified via `lsusb` (no UPS attached) | Skipped per hardware availability | **SKIPPED (Hardware Not Attached)** |

---

## 2. Service Deployment & Verification Matrix

| Component | Systemd Unit / Endpoint | Status | Validation Evidence |
|---|---|---|---|
| **Firewall (`nftables`)** | `storage-firewall.service` (`inet storage_guard`) | **PASS (`active/enabled`)** | Default `input policy drop`; LAN `192.168.1.0/24` allowed `{22, 445, 8080, 9090}`; two-tier VPN isolation: Employee `wg0` peers restricted strictly to `10.10.10.1:445`, while `@admin_vpn` set peers are allowed to `{22, 445, 8080, 9090}` and NAT-forwarded to `192.168.1.0/24` |
| **Samba File Server** | `smbd.service` (`SMB3_00`, port `445`) | **PASS (`active/enabled`)** | `testparm -s` clean; `access based share enum = Yes`; verified live RBAC read/write/overwrite/deny across `PRJ001`, `FINANCE`, `LIBRARY` |
| **DuckDNS Dynamic DNS** | `duckdns.service` & `duckdns.timer` (`naman-storage.duckdns.org`) | **PASS (`active/enabled`)** | Enforced `--ipv4` on dual-stack fiber; `duckdns.service` `Result=success`; public IPv4 matches DNS `A` record |
| **WireGuard Split-Tunnel VPN** | `wg-quick@wg0.service` (`10.10.10.1/24`, UDP `:51820`) | **PASS (`active/enabled`)** | Verified live external WAN + mobile 4G handshakes via `naman-storage.duckdns.org:51820`, two-tier split-tunnel routing (Employee `10.10.10.1/32` vs Admin `10.10.10.1/32, 192.168.1.0/24`, never `0.0.0.0/0` or `DNS`), `.conf` download & SVG QR provisioning, SMB3 file transfer over `10.10.10.1:445`, and `nftables` isolation |
| **ZFS Snapshots (Sanoid)** | `sanoid.timer` (`/etc/sanoid/sanoid.conf`) | **PASS (`active/enabled`)** | Initial `@autosnap_*_monthly`, `_daily`, and `_hourly` snapshots created cleanly on `storage/projects` |
| **Restic Backup Engine** | `/usr/local/sbin/storage-backup` (`scripts/backup-run.sh`) | **ENGINE PASS / OAUTH PENDING** | Private mount namespace `mount -t zfs -o ro` + Restic backup/check/restore SHA-256 verified on live ZFS; awaiting manual Google Drive OAuth enrollment (`scripts/backup.sh`) |
| **Cockpit Console** | `cockpit.socket` (`:9090`, LAN-restricted) | **PASS (`active/enabled`)** | Listening on `:9090`, restricted to trusted LAN & `@admin_vpn` by `storage_guard` |
| **Health Monitoring & Scrub** | `storage-health.timer`, `smartmontools.service`, `zfs-scrub-monthly@storage.timer` | **PASS (`active/enabled`)** | Hourly `/usr/local/sbin/storage-verify` active; `0` failed systemd units |
| **Web Portal (`Storage Server Manager`)** | `storage-portal.service` (`http://192.168.1.73:8080`, LAN & Admin-VPN) | **PASS (`active/enabled`)** | Protected by `storage_guard` (trusted LAN + `@admin_vpn`; blocked on WAN & Employee `wg0`), Basic Auth (`>=16` chars), CSRF, Host/IP allowlist, Project Create/Edit modal with descriptions, safe empty-project deletion, and VPN `.conf`/QR provisioning |
| **XFCE Desktop, LightDM & Chrome** | `lightdm.service` (`lightdm-gtk-greeter` + `xfce` + `google-chrome-stable`) | **PASS (`active/enabled`)** | Fixed LightDM default session (`user-session=xfce`) + `dbus-x11`; installed official Google Chrome for OAuth & local portal management |
| **TeamViewer Host** | `teamviewerd.service` (`v15.84.6`) | **RUNNING (Manual Account Assignment Pending)** | Daemon active; assign to company account with MFA from local XFCE desktop |

---

## 3. Production Defects Discovered & Fixed in GitHub (`main`)

1. **Optional `archive` Pool Handling (`763128f`):** `scripts/snapshot.sh`, `scripts/verify.sh`, and `scripts/backup-run.sh` previously failed unconditionally when the secondary HDD `archive` pool was not attached. Updated all three scripts to dynamically include `archive` only when imported/mounted while keeping primary `storage/projects` checks strict.
2. **OpenZFS Snapshot Mounting in Private Mount Namespace (`db06acd`):** On Ubuntu 24.04 (`Linux 6.8`, OpenZFS `2.2`), `mount --bind "$mp/.zfs/snapshot/$stamp"` inside `unshare --mount --propagation private` failed with `ELOOP` (`Too many levels of symbolic links`). Replaced with direct read-only ZFS snapshot mounting (`mount -t zfs -o ro "$ds@$stamp" "$dest"`), verified end-to-end with Restic backup, integrity check, and SHA-256 restore verification.
3. **LAN-Restricted Web Portal Service Mode (`f5f5c54`):** Added `--service` and `--lan` flags to `web-portal/start.sh`, `PORTAL_BIND` / `PORTAL_ALLOWED_HOSTS` + WireGuard subnet (`10.10.10.0/24`) denial in `web-portal/server.py`, HTTP clipboard fallback in `web-portal/static/app.js`, and Admin CIDR port `8080` rule in `scripts/firewall.sh`.
4. **LightDM XFCE Session Loop on Ubuntu Server 24.04 (`e17242e`):** `apt-get install xfce4 lightdm` pulled `unity-greeter` requesting non-existent `ubuntu` session and omitted `dbus-x11`. Updated `scripts/desktop.sh` to install `dbus-x11`, `lightdm-gtk-greeter`, and `xfce4-terminal` and configure `/etc/lightdm/lightdm.conf.d/60-xfce.conf` (`user-session=xfce`).
5. **Dual-Stack IPv6 DuckDNS Update Fix (`efad2dd`):** Added `--ipv4` to `curl` in `duckdns/update.sh` so dual-stack IPv4/IPv6 ISP connections always register the router's public IPv4 `A` record rather than an IPv6 address, and auto-prefilled `<domain>.duckdns.org` in the Web Portal VPN view.

---

## 4. Remaining Manual Administrator Actions

1. **Router NAT / Port Forwarding for External WireGuard Clients:**
   - Reserve static DHCP lease `192.168.1.73` for `naman-storage` (`enp6s0`) on router `192.168.1.1`.
   - Forward external **UDP `51820`** → **`192.168.1.73:51820`** (never forward TCP `445`, `22`, `8080`, or `9090`).
2. **Google Drive Backup Enrollment (`rclone` OAuth):**
   - Run `sudo bash /opt/home-storageserver-toolkit/scripts/backup.sh` on the server (XFCE terminal or SSH headless OAuth), authenticate the dedicated company Google Drive account, and type `INIT` to activate `storage-backup.timer`, then run an initial backup (`sudo systemctl start storage-backup.service`) and test restore (`operation.sh` menu `6`).
3. **TeamViewer Host Account Assignment:**
   - Log into the local XFCE desktop on `naman-storage`, open TeamViewer Host, assign the device to the company TeamViewer account with MFA enabled, and restrict access to authorized administrators.
