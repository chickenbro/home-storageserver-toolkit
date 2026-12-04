# 05 — Validation và troubleshooting

## Lab không phá dữ liệu
Chạy `bash docker-lab/lab.sh`: chọn `1` build/khởi động lab, `2` mở `storage-admin` tạo dự án/user bằng số, `3` chạy kiểm thử RBAC & persistence tự động (`docker-lab/test.sh`), `4` test SMB theo tài khoản, `9` backup/restore Restic (`local` hoặc `storage-backup-lab`), `10` chạy kiểm thử Restic backup/restore tự động (`docker-lab/test-backup.sh`). Lab dùng filesystem local trên Docker volume cô lập, không privileged, không đụng đĩa vật lý, không kiểm thử ZFS/VPN/nftables/UPS; port 1445 chỉ bind loopback (`127.0.0.1`). Menu `7` (`DELETE-LAB`) xóa dữ liệu lab. Xem báo cáo chi tiết tại `docker-lab/TEST-REPORT.md`.

## Production acceptance
Chạy `operation.sh` menu 3 sau backup đầu tiên (`operation.sh` menu 4). Kiểm tra từng PASS/FAIL, không chỉ exit code. Verify kiểm tra service/timer, mount, storage health, capacity, firewall và lần backup; không chứng minh remote connectivity hay restore. Thực hiện ACCEPTANCE.md: external VPN, SMB deny, ACL, reboot, backup/restore, UPS và workload CAD thực tế. Kiểm tra archive health riêng bằng zpool status archive.

## Troubleshooting
- Disk LOCKED: không wipe; xác minh partition/signature/mount/serial và migration plan.
- VPN không handshake: DuckDNS IP, CGNAT, port forwarding UDP, firewall, key, peer IP.
- SMB denied: kiểm tra role/project, id USER, getfacl, testparm, smbstatus, reconnect.
- Backup fail: mountpoints, rclone OAuth/quota, password, journal, snapshots còn sót. Không xóa snapshot không rõ nguồn.
- Firewall: console trực tiếp, review /root/nftables-before-storage.nft; không nạp backup ruleset mù quáng.
- UPS: nut-scanner -U, upsc, journal; driver khác USB HID cần cấu hình riêng.

## Giới hạn đã biết
Docker Lab đã kiểm thử tự động Samba SMB3, POSIX ACL, toàn bộ bảng RBAC 7 vai trò, thu hồi quyền, khóa user, persistence qua restart/recreate và local Restic backup/restore (`docker-lab/TEST-REPORT.md`). Tuy nhiên chưa nghiệm thu trên phần cứng Ubuntu 24.04 thật (ZFS, WireGuard, nftables, DuckDNS, systemd timers, CAD concurrency thực tế và UPS). Installer tương tác, có thể dừng khi một bước lỗi. Không transaction xuyên Linux/ZFS/Samba. Monitoring local journal, chưa có external alert; retention Restic chưa tự động. Không có automated disk replacement hay destructive restore. Disk wizard không phải công cụ migration. Kiểm tra unit/package compatibility trên host. Không cam kết production-ready trước khi hoàn tất ACCEPTANCE.md trên máy chủ thật.
