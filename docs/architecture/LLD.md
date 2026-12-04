# Low-Level Design — Home Storage Server Toolkit

Version 1.0.0 | Implementation mapping, pending host validation.

## Network
```mermaid
flowchart LR
 C[Remote Windows] -->|DNS lookup| D[DuckDNS]
 C -->|UDP 51820| R[Router NAT]
 R -->|UDP 51820| F[nftables input]
 F --> W[wg0 10.10.10.1/24]
 W -->|TCP 445| S[Samba]
 L[Trusted LAN CIDR] -->|TCP 445| F
 F --> S
 A[Admin CIDR] -->|TCP 22 / 9090| F
 F --> K[SSH / Cockpit]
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
| Role | Project access |
|---|---|
| Director | RW all |
| Project Manager / Designer | RW assigned; RO LIBRARY |
| Viewer | RO assigned; RO LIBRARY |
| Accountant | RW FINANCE |
| System Admin / Backup Operator | No automatic SMB access |

Per-project Linux groups st_PROJECT_rw/ro (lowercase), inherited ACL, Samba valid users and write list. State /var/lib/toolkit/state.json. Disable SMB and revoke VPN separately; check existing sessions.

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
| Installer | install.sh |
| Disk wizard | scripts/storage.py |
| Firewall | scripts/firewall.sh |
| Samba / RBAC | admin.py |
| VPN | scripts/wireguard.sh |
| DDNS | duckdns/ |
| Snapshots | scripts/snapshot.sh |
| Backup | scripts/backup.sh, scripts/backup-run.sh |
| Restore / import | scripts/restore.sh, scripts/recovery.sh |
| Monitoring / UPS | scripts/monitor.sh, scripts/verify.sh, scripts/ups.sh |

## Validation
Use ACCEPTANCE.md for external VPN, deny tests, reboot, restore, UPS and CAD workload. Monitoring is local journal only. Archive is single disk. No production integration results yet.
