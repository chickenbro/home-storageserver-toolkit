# Low-Level Design — Home Storage Server Toolkit

Version 1.0.0 | Implementation mapping, pending host validation.

## Network
```mermaid
flowchart LR
 subgraph HOME[Remote employee homes]
 C1[PC 1 - CAD - WG 10.10.10.2]
 C2[PC 2 - CAD - WG 10.10.10.3]
 CN[PC N - CAD - unique WG IP]
 end
 C1 & C2 & CN -.->|DNS lookup| D[DuckDNS]
 C1 & C2 & CN -->|Encrypted SMB in UDP 51820| I[Internet]
 C1 & C2 & CN -.->|Direct web traffic| WEB[Internet services]
 subgraph OFFICE[Office network]
 R[Router NAT] -->|UDP 51820| F[nftables input]
 L[Office CAD PCs] -->|LAN TCP 445| F
 A[Admin PC] -->|TCP 22 / 9090| F
 subgraph HOST[Ubuntu server]
 F --> W[wg0 10.10.10.1/24]
 W -->|Inner TCP 445| S[Samba]
 F --> S
 F --> K[SSH and Cockpit]
 S --> Z[Project ACL and ZFS]
 end
 end
 I --> R
```
LAN and admin CIDRs are entered at installation, not hardcoded. VPN peers use unique 10.10.10.2–254 addresses; client AllowedIPs 10.10.10.1/32, keepalive 25s. No IP forwarding required for host-only SMB. DNS changes may require client reconnect.

## Storage layout
```mermaid
flowchart TB
 O[500 GB OS NVMe - locked]
 A[2 TB NVMe A] --> M[storage mirror]
 B[2 TB NVMe B] --> M
 M --> P[storage/projects]
 P --> P1[PRJ001 dataset]
 P --> P2[PRJ002 dataset]
 P --> F[FINANCE dataset]
 P --> L[LIBRARY dataset]
 H[2 TB HDD] --> X[archive pool]
 P1 -->|Offline copy; retain original| X
```
Mountpoints /storage/projects and /archive. ZFS ashift=12, lz4, POSIX ACL, xattr=sa for projects, autotrim on active pool. Wizard enumerates disks, partitions, serials, signatures, holders and by-id; rechecks identity and SMART before creation, no force. Existing disks with signatures are locked. Keep capacity below 80%.

## Access control
| Role | Assigned project | Other project | FINANCE | LIBRARY |
|---|---|---|---|---|
| System Admin | NONE | NONE | NONE | NONE |
| Director | RW | RW | RW | RW |
| Project Manager | RW | NONE | NONE | RO |
| Designer | RW | NONE | NONE | RO |
| Viewer | RO | NONE | NONE | RO |
| Accountant | NONE | NONE | RW | NONE |
| Backup Operator | NONE | NONE | NONE | NONE |

Multiple roles and project assignments can be selected by comma-separated numbers. Effective access is the maximum of all role grants (RW > RO > NONE); disabled accounts override every grant. Project assignments are account-wide, not per-role. System Admin and Backup Operator labels do not grant OS privileges. Removing a role recalculates access from remaining roles. Revoke VPN separately and verify active sessions.

Per-project Linux groups st_PROJECT_rw/ro (lowercase), setgid `2770` + inherited POSIX ACL (`u::rwx,g::rwx,g:st_PROJECT_ro:rx,o::---`), Samba `valid users`, `write list`, and collaborative masks (`create mask = 0660`, `force create mode = 0660`, `directory mask = 2770`, `force directory mode = 2770`, `map archive = no`) so all `RW` roles on a shared project can modify/overwrite and delete files created by peers without degrading the POSIX ACL mask. State `/var/lib/toolkit/state.json`. Disable SMB and revoke VPN separately; active user `smbd` workers and shares are closed on disable.

## Backup flow
```mermaid
sequenceDiagram
 participant T as systemd timer 02:00
 participant Z as ZFS
 participant R as Restic
 participant G as Google Drive via Rclone
 T->>Z: Recursive snapshots active and archive
 T->>Z: Bind snapshot views in private mount namespace
 T->>R: Backup views and configuration
 R->>G: Encrypted repository write
 R->>G: Repository check
 T->>Z: Cleanup temporary snapshots
```
Sanoid retention hourly 24, daily 14, monthly 3. Restic retention manual. Restore to isolated staging, compare hashes and ACL before copying live. Secrets root-only and recovery copies offline. Application consistency requires closing CAD files.

## Implementation mapping
| Component | Source |
|---|---|
| Setup & operations menus | setup.sh, operation.sh (install.sh legacy wrapper) |
| Disk wizard | scripts/storage.py |
| Firewall | scripts/firewall.sh |
| Samba / RBAC | admin.py, entrypoint.sh |
| VPN | scripts/wireguard.sh |
| DDNS | duckdns/ |
| Snapshots | scripts/snapshot.sh |
| Backup | scripts/backup.sh, scripts/backup-run.sh |
| Restore / import / archive | scripts/restore.sh, scripts/recovery.sh, scripts/archive.sh |
| Monitoring / UPS | scripts/monitor.sh, scripts/verify.sh, scripts/ups.sh |
| Docker Lab & QA | docker-lab/lab.sh, docker-lab/backup.sh, docker-lab/test.sh, docker-lab/test-backup.sh |
| Windows client | client-setup/install.ps1, client-setup/connect-storage.ps1, client-setup/lab-client.ps1, client-setup/disconnect-storage.ps1 |

## Validation
Use ACCEPTANCE.md for external VPN, deny tests, reboot, restore, UPS and CAD workload. Monitoring is local journal only. Archive is single disk. No production integration results yet.

## Remote file access sequence
```mermaid
sequenceDiagram
 participant C as Windows CAD workstation
 participant D as DuckDNS
 participant V as Office WireGuard endpoint
 participant S as Samba
 participant Z as ZFS project dataset
 C->>D: Resolve VPN endpoint
 C->>V: WireGuard handshake UDP 51820
 C->>S: SMB session over tunnel, individual credentials
 S->>Z: Authorize share and filesystem ACL
 C->>S: Open/read/write/lock file
 S->>Z: Read/write data
 Z-->>S: Result
 S-->>C: SMB response
 Note over C: CAD processing and rendering stay local
```
Example Windows mapping: `net use Z: \\10.10.10.1\PRJ001 /user:designer01 *` (password prompt). Addresses .2 and .3 are examples only; assign unique peers. Test from a mobile hotspot, including normal internet routing and actual CAD save/locking behavior.

## Mandatory storage-only VPN acceptance
Client AllowedIPs must be exactly 10.10.10.1/32; no default routes (IPv4 or IPv6), no VPN DNS override. Server firewall permits only TCP445 to 10.10.10.1 from wg0 and drops all other wg0 input and forwarding in both directions, even if client edits routes. No VPN NAT or proxy service. On Windows compare `curl.exe -4 https://api.ipify.org` before and after VPN activation (same public IP on unchanged connection); inspect `Get-NetRoute -InterfaceAlias <WireGuard interface>` and verify SMB via `Test-NetConnection 10.10.10.1 -Port 445`. Verify web access remains direct. On server inspect `sudo nft list table inet storage_guard` and confirm forward drop counters with a controlled test peer attempting external routing. Repeat after reboot. Do not sign off if any test fails.
