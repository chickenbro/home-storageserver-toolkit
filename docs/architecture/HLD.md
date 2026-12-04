# High-Level Design — Home Storage Server Toolkit

Version 1.0.0 | Proposed baseline — chưa nghiệm thu production.

## Architecture
```mermaid
flowchart TB
 subgraph HOME[Remote locations - home or anywhere]
 U1[Designer 1 - Windows CAD + WireGuard]
 U2[Designer 2 - Windows CAD + WireGuard]
 U3[Designer 3 to N - Windows CAD + WireGuard]
 end
 U1 & U2 & U3 -->|Encrypted SMB over WireGuard| I[Internet]
 U1 & U2 & U3 -.->|Normal internet traffic - direct| WEB[Web and cloud services]
 D[DuckDNS] -.->|Endpoint DNS resolution| HOME
 subgraph OFFICE[Company office]
 R[ISP router - UDP 51820 forward]
 L[Office Windows CAD PCs] -->|LAN SMB3| F
 subgraph SERVER[Ubuntu storage server]
 F[nftables] --> V[WireGuard wg0]
 F --> M[Samba SMB3]
 V --> M
 M --> A[Project ACL and RBAC]
 A --> Z[ZFS active mirror]
 Z -.->|Manual archive copy| H[Archive HDD]
 Z & H --> N[ZFS snapshots]
 N --> B[Restic and Rclone]
 U[DDNS timer]
 C[Cockpit and local XFCE] --> O[Administration]
 O --> A
 P[UPS and NUT] --> S1[Controlled shutdown]
 end
 R --> F
 end
 I --> R
 U -.->|HTTPS update| D
 B -->|Encrypted backup| G[Google Drive]
```

## Physical design
Existing i7-14700K, 16 GB RAM (32 GB recommended), 500 GB OS NVMe, 2 x 2 TB NVMe mirror, existing 2 TB HDD archive only after verified migration if occupied. 2.5 GbE LAN subject to actual network equipment. Single host, single router and single archive disk are failure domains; mirror is not backup.

## Security and availability
No public SMB or management ports. Router forwards UDP 51820 only. LAN and VPN SMB access restricted by firewall and project ACL. Per-device VPN keys and individual Samba accounts. Internet remains direct for remote clients. DuckDNS requires reachable public IPv4; CGNAT needs ISP intervention or alternative VPN. RPO target 24h conditional on successful nightly backup; RTO measured during restore, not guaranteed. No HA claim.

## Scope
5–8 concurrent CAD users; benchmark actual workload. WAN SMB latency and application locking may limit suitability; do not use unsupported Revit Central Model over WAN. Google Drive is not immutable backup; maintain independent offline copy.

## Remote working model
Each employee runs CAD/3D locally on their own Windows workstation. Open/save project files via SMB over WireGuard, not remote desktop. Only the storage VPN IP is routed through the tunnel; web traffic stays on the employee's internet connection. Office employees use the LAN directly. The server performs file storage, access control and backup, not rendering.
