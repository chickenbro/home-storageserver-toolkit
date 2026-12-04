# Local Storage Admin Console (`web-portal/`)

Interactive, zero-dependency, localhost-only administration console for `home-storageserver-toolkit`. Shares `/var/lib/toolkit/state.json` and the `fcntl` admin lock with `storage-admin` without ever exposing arbitrary shell execution.

## Architecture & Separated UI Files
- `web-portal/server.py` — Localhost-only HTTP/JSON API server, real-time telemetry collector (`CPU`, `RAM`, `Disk`, `Uptime`, `Services`), and `storage-admin` RBAC bridge.
- `web-portal/operations.py` — Allowlisted background job runner for Restic backup/restore/check and production server setup.
- `web-portal/static/index.html` — Semantic Admin Console layout (`Storage Server Manager`).
- `web-portal/static/styles.css` — Dark enterprise dashboard theme with hardware-accelerated transitions (`prefers-reduced-motion` and pointer-hover aware).
- `web-portal/static/app.js` — Interactive client application (SVG resource ring gauges, per-project usage donut chart, CRUD modals, live RBAC matrix, Restic snapshot manager, and subdirectory File Browser).

## Quick Start

### Docker Lab (with Live WireGuard VPN + Web Portal)
```bash
bash docker-lab/lab.sh   # Select menu 13 (VPN + Web Portal) or menu 12 (Web Portal only), or run directly:
PORTAL_PASSWORD='YourStrongPassword16+!' docker compose -p storage-lab -f compose.yaml -f docker-lab/portal-compose.yaml -f docker-lab/vpn-compose.yaml up -d --build
```
Open `http://localhost:8080` (`admin` / your `PORTAL_PASSWORD`). When started with `docker-lab/vpn-compose.yaml`, `storage` runs a real kernel WireGuard interface `wg0` (`10.10.10.1/24`, UDP `127.0.0.1:51820`) alongside a companion `vpn-client` container (`AllowedIPs = 10.10.10.1/32`) controllable from the **VPN (WireGuard)** view.

### Production Ubuntu 24.04 Host
```bash
sudo bash web-portal/start.sh
```
Open `http://localhost:8080` from the local console (or an explicit SSH local port forward). Never expose plain HTTP `:8080` on LAN/WAN interfaces.

## Interactive Capabilities
- **Overview Dashboard:** Live KPI cards for active/disabled SMB accounts, configured shares, disk capacity bar (`/storage/projects`), Samba `smbd` SMB3 status, recent background jobs, and audit trail.
- **Users & RBAC:** Instant search/filter, 1-step user provisioning (username, SMB password generator, multi-role + multi-project checkboxes, live effective permission preview), per-row **Edit Access** modal, **Reset Password** modal, and **Disable / Enable** account control (immediately terminating active `smbd` sessions on disable).
- **Projects & Shares:** 1-click provisioning for next sequential `PRJ00X`, `FINANCE`, `LIBRARY`, or custom `PRJ` IDs; copyable Windows UNC path; and **Share Inspector** modal showing top-level files/folders and POSIX ACLs (`getfacl`).
- **Permission Matrix:** Live cross-tabulation (`Users × Shares` with `RW` / `RO` / `NONE` / `DISABLED` badges) alongside the canonical 7-role RBAC policy reference.
- **Encrypted Restic Backup & Restore:** Switch between Local Repository (`/lab-backup/repository`) and Google Drive (`storage-backup-lab`), initialize repositories (`INIT` confirmation), trigger backups and `restic check --read-data`, browse parsed snapshots in a table, and run 1-click staged restores (`RESTORE` confirmation) to isolated `0700` staging directories (`/lab-restore/portal-restore-*`).
- **Diagnostics, Jobs & Production Setup:** Live `df -h` + `smbstatus` diagnostics, 1-click `Reconcile State & ACLs`, auto-polling background job console, `/var/lib/toolkit/audit.log` viewer, and allowlisted ZFS/nftables/WireGuard controls on production hosts.

## Security Model
- **Loopback Guard:** Rejects any `Host` header outside `localhost:<port>` / `127.0.0.1:<port>` (`HTTP 403`) and binds `127.0.0.1` (`docker-lab/portal-compose.yaml` publishes `127.0.0.1:8080:8080`).
- **Authentication & CSRF:** Enforces `PORTAL_PASSWORD` >= 16 characters, constant-time Basic Auth (`hmac.compare_digest`), and per-boot random CSRF tokens (`X-CSRF-Token` / `csrf` field) on every state-changing `POST`.
- **Strict Nonce CSP:** Self-contained HTML/CSS/JS with per-boot cryptographic `script-src 'nonce-...'`, `default-src 'none'`, `frame-ancestors 'none'`, and zero external CDN requests.

### Optional remote administration
Guided Setup → XFCE Desktop or TeamViewer Host. Host installation requires explicit confirmation and is rejected in Docker Lab. Account assignment, MFA and commercial licensing are manual. See [Greenfield Setup](../docs/GREENFIELD-SETUP.md). Portal remains loopback-only.
