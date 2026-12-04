# High-Level Design — Home Storage Server Toolkit

Version 1.0.0 | Proposed baseline — chưa nghiệm thu production.

## Architecture
```mermaid
flowchart TB
 W[Windows CAD / 3D remote] -->|WireGuard UDP 51820| R[ISP router / public IPv4]
 D[DuckDNS] -. DNS resolution .-> W
 L[Windows LAN clients] -->|SMB3 TCP 445| F
 R --> F
 subgraph S[Ubuntu Server 24.04 LTS]
 F[nftables] --> V[WireGuard wg0]
 F --> M[Samba SMB3]
 V --> M
 M --> A[Project ACL / RBAC]
 A --> Z[ZFS active mirror]
 Z --> H[Archive HDD]
 Z --> N[ZFS snapshots]
 H --> N
 N --> B[Restic + Rclone]
 U[DDNS timer] -. HTTPS update .-> D
 C[Cockpit / local XFCE] --> O[Administration]
 O --> A
 P[UPS / NUT] --> S1[Controlled shutdown]
 end
 B -->|Encrypted backup| G[Google Drive]
```

## Physical design
Existing i7-14700K, 16 GB RAM (32 GB recommended), 500 GB OS NVMe, 2 x 2 TB NVMe mirror, existing 2 TB HDD archive only after verified migration if occupied. 2.5 GbE LAN subject to actual network equipment. Single host, single router and single archive disk are failure domains; mirror is not backup.

## Security and availability
No public SMB or management ports. Router forwards UDP 51820 only. LAN and VPN SMB access restricted by firewall and project ACL. Per-device VPN keys and individual Samba accounts. Internet remains direct for remote clients. DuckDNS requires reachable public IPv4; CGNAT needs ISP intervention or alternative VPN. RPO target 24h conditional on successful nightly backup; RTO measured during restore, not guaranteed. No HA claim.

## Scope
5–8 concurrent CAD users; benchmark actual workload. WAN SMB latency and application locking may limit suitability; do not use unsupported Revit Central Model over WAN. Google Drive is not immutable backup; maintain independent offline copy.
