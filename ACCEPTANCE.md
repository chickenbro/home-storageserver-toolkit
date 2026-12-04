# Acceptance checklist
- Record disk serials from labels and wizard; OS/partitioned disks must be locked. Select two empty 2TB NVMe for mirror and empty HDD for archive. If HDD contains data, stop; arrange separate backup/migration.
- Verify zpool status, mountpoints and capacity. Do not simulate disk failure on live data.
- Verify firewall from LAN, VPN and external network; TCP445 must not be public. Router UDP51820 forwarding and public IPv4 must be configured manually.
- Create project and designer/viewer users; assign project. Test read/write and denied write, denied other project, reconnect after revocation.
- Create WireGuard peer, import config on Windows, test from mobile hotspot, map \\10.10.10.1\PRJ001. Verify normal internet remains direct. Revoke test peer.
- Confirm DuckDNS resolves public IP; check journal. Reconnect client after IP changes.
- Run backup via `operation.sh` menu 4, inspect journal (`operation.sh` menu 5), restore sample via `operation.sh` menu 6 and compare hashes. Keep restic password and recovery credentials offline. Snapshot consistency is filesystem-level, not application-level; close CAD files before backup.
- Verify NUT upsc output and controlled shutdown with maintenance window; USB HID only automated. Other drivers require manual configuration.
- Check hourly health journal, SMART, scrub timer. No external alert delivery configured; review logs or connect alert service separately.
- Reboot and repeat local verification and external client access. Benchmark actual CAD workload. Do not sign off until all relevant checks pass.

## Mandatory storage-only VPN acceptance
Client AllowedIPs must be exactly 10.10.10.1/32; no default routes (IPv4 or IPv6), no VPN DNS override. Server firewall permits only TCP445 to 10.10.10.1 from wg0 and drops all other wg0 input and forwarding in both directions, even if client edits routes. No VPN NAT or proxy service. On Windows compare `curl.exe -4 https://api.ipify.org` before and after VPN activation (same public IP on unchanged connection); inspect `Get-NetRoute -InterfaceAlias <WireGuard interface>` and verify SMB via `Test-NetConnection 10.10.10.1 -Port 445`. Verify web access remains direct. On server inspect `sudo nft list table inet storage_guard` and confirm forward drop counters with a controlled test peer attempting external routing. Repeat after reboot. Do not sign off if any test fails.

## Optional TeamViewer Host acceptance
- [ ] If installed: company account assignment, MFA and authorized admin allowlist verified; commercial license confirmed.
- [ ] External remote desktop connection and post-reboot access verified; no new router port forwards; employee VPN remains SMB-only.
- [ ] If not required: Host absent or service disabled.
