# 05 — Validation và troubleshooting

## Lab không phá dữ liệu
`docker compose up -d --build` rồi `docker compose exec storage storage-admin`. Tạo PRJ001/PRJ002, designer/viewer/director, gán project. `docker compose exec storage smbclient //127.0.0.1/PRJ001 -U designer01` và thử put/get/del. Viewer không được put/del; designer không được vào project khác. Test restart và revoke. Lab dùng filesystem local, không kiểm thử ZFS/VPN/UPS; port 1445 bind loopback. `docker compose down -v` xóa dữ liệu lab.

## Production acceptance
Chạy menu 13 sau backup đầu tiên. Kiểm tra từng PASS/FAIL, không chỉ exit code. Verify kiểm tra service/timer, mount, storage health, capacity, firewall và lần backup; không chứng minh remote connectivity hay restore. Thực hiện ACCEPTANCE.md: external VPN, SMB deny, ACL, reboot, backup/restore, UPS và workload CAD thực tế. Kiểm tra archive health riêng bằng zpool status archive.

## Troubleshooting
- Disk LOCKED: không wipe; xác minh partition/signature/mount/serial và migration plan.
- VPN không handshake: DuckDNS IP, CGNAT, port forwarding UDP, firewall, key, peer IP.
- SMB denied: kiểm tra role/project, id USER, getfacl, testparm, smbstatus, reconnect.
- Backup fail: mountpoints, rclone OAuth/quota, password, journal, snapshots còn sót. Không xóa snapshot không rõ nguồn.
- Firewall: console trực tiếp, review /root/nftables-before-storage.nft; không nạp backup ruleset mù quáng.
- UPS: nut-scanner -U, upsc, journal; driver khác USB HID cần cấu hình riêng.

## Giới hạn đã biết
Chưa test Ubuntu thật, Docker integration, restore thực tế, CAD concurrency hay UPS. Installer tương tác, có thể dừng khi một bước lỗi. Không transaction xuyên Linux/ZFS/Samba. Monitoring local journal, chưa có external alert; retention Restic chưa tự động. Không có automated disk replacement hay destructive restore. Disk wizard không phải công cụ migration. Kiểm tra unit/package compatibility trên host. Không cam kết production-ready.
