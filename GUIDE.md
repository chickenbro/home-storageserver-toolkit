# Hướng dẫn triển khai Home Storage Server Toolkit

> **Hai menu server:** `sudo bash setup.sh` dùng cho cài đặt/cấu hình (1–11, 14, 15, 20). `sudo bash operation.sh` dùng cho vận hành (5, 12, 13, 16–19, 21). Chuyển sang operation.sh trước khi tạo user/project, backup, restore hoặc verify. Menu 5 VPN có ở cả hai. install.sh chỉ là wrapper tương thích cũ.

## 1. Kiến trúc và cấu hình

Windows CAD/3D → LAN hoặc WireGuard → nftables → Samba SMB3 → ACL → ZFS. DuckDNS cập nhật IP public; backup Restic qua Rclone tới Google Drive. CPU i7-14700K, RAM hiện tại 16GB (khuyến nghị 32GB), NVMe OS 500GB, hai NVMe 2TB mirror, HDD archive 2TB riêng. SSD model tùy hàng có sẵn. Không cần GPU nếu chỉ làm file server. Dung lượng mirror khoảng 1.82 TiB trước overhead, giữ dưới 80% gồm snapshot. HDD archive đơn không chịu lỗi.

## 2. Chuẩn bị
- Ubuntu Server 24.04 LTS trên ổ OS đã xác minh. Ngắt ổ dữ liệu khi cài OS nếu có thể. Cập nhật BIOS/microcode, ưu tiên thiết lập Intel mặc định, không ép xung; kiểm tra nhiệt độ và nguồn.
- Sao lưu dữ liệu cũ độc lập, ghi model/serial từng ổ, xác minh restore. Không xóa partition chỉ để wizard cho phép chọn.
- LAN IP cố định hoặc DHCP reservation; router có public IPv4, quyền port forwarding; DuckDNS subdomain/token; Google Drive OAuth; UPS USB HID nếu có.
- Dùng console tại máy. Installer dành cho host mới, không tự migrate Samba/firewall hiện hữu.

## 3. Cài đặt
```bash
sudo bash setup.sh
```
Chọn 20 để inventory; chọn 14, nhập INSTALL sau khi kiểm tra. Guided setup cài packages, yêu cầu chọn disk mirror và archive, cấu hình firewall, Samba, DuckDNS, WireGuard, snapshot, backup, Cockpit, monitoring, XFCE tùy chọn và UPS. Không phải unattended installer. Nếu lỗi, đọc thông báo và chạy lại từng mục; không chạy lại toàn bộ một cách mù quáng. Packages có thể dừng Samba; init ghi lại smb.conf. Xem [disk safety](docs/01-disk-safety.md) trước khi xác nhận ERASE.

## 4. Menu tham chiếu
| Mục | Chức năng |
|---|---|
| 1–4 | Packages, disk wizard, firewall, Samba |
| 5–8 | WireGuard, DuckDNS, snapshots, backup |
| 9–12 | Cockpit, XFCE, UPS, quản trị user/project |
| 13–16 | Verify, guided setup, monitoring, import pool |
| 17–20 | Restore staging, archive copy, backup ngay, preflight |

## 5. Network và người dùng
Xem [network](docs/02-network.md) và [operations](docs/03-operations.md). Tạo PRJ001, PRJ002, FINANCE, LIBRARY khi cần. Tạo tài khoản riêng, gán role và project. Kiểm tra read/write, deny và offboarding. Không public TCP445. Không dùng Revit Central Model qua WAN SMB nếu không được nhà cung cấp hỗ trợ.

## 6. Backup, giám sát, nghiệm thu
Xem [backup/DR](docs/04-backup-dr.md), [validation](docs/05-validation.md) và ACCEPTANCE.md. Chạy backup lần đầu và restore mẫu; kiểm tra hash, ACL, quyền truy cập, reboot và VPN từ mạng ngoài. Monitoring hiện chỉ ghi journal, không gửi cảnh báo ngoài. UPS USB HID cần kiểm thử shutdown trong maintenance window. Không đưa dữ liệu thật vào trước khi nghiệm thu.
