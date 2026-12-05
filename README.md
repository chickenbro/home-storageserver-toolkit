# Home Storage Server Toolkit

> **Hai menu server:** `sudo bash setup.sh` (1–14) để cài đặt; `sudo bash operation.sh` (1–8) để vận hành. VPN: setup 6 hoặc operation 2. install.sh là wrapper cũ.

Bộ cài đặt & quản trị cho Ubuntu Server 24.04 LTS chuyên dụng, phục vụ đội ngũ thiết kế CAD/3D (`Release v0.0.1` — đã nghiệm thu và vận hành thực tế trên phần cứng ZFS + WireGuard 2 tầng + Web Portal).

## Bắt đầu
**Cài đặt từ máy trắng hoặc chưa có kinh nghiệm:** [Greenfield Setup — hướng dẫn tiếng Việt từ A đến Z](docs/GREENFIELD-SETUP.md).

1. Đọc [hướng dẫn triển khai](GUIDE.md) và [an toàn ổ đĩa](docs/01-disk-safety.md).
2. Sao lưu dữ liệu cũ, chuẩn bị console trực tiếp, DuckDNS, Google Drive và quyền router.
3. Chạy `sudo bash setup.sh`, chọn `14` để inventory phần cứng, sau đó chọn `1` để guided setup (hoặc chạy từng bước 2 → 13).
4. Chạy `sudo bash operation.sh`, chọn `1` tạo project/user, `4` chạy backup đầu tiên, `6` restore thử, `3` kiểm tra hệ thống.
5. Hoàn thành [checklist nghiệm thu](ACCEPTANCE.md) trước khi đưa dữ liệu thật vào.

## Tài liệu
- [HLD — Kiến trúc tổng thể và remote users](docs/architecture/HLD.md)
- [LLD — Network, storage và remote file flow](docs/architecture/LLD.md)
- [01 — Disk safety](docs/01-disk-safety.md)
- [02 — Network, VPN và Windows](docs/02-network.md)
- [03 — Quản trị người dùng và dự án](docs/03-operations.md)
- [04 — Backup và DR](docs/04-backup-dr.md)
- [05 — Kiểm thử, giới hạn và troubleshooting](docs/05-validation.md)
- [RBAC Matrix — Bảng phân quyền đa vai trò](docs/RBAC-MATRIX.md)
- [Docker Lab — Môi trường kiểm thử không phá dữ liệu](docker-lab/README.md)
- [Hướng dẫn tổng thể](GUIDE.md)

Không commit token, mật khẩu, private key hoặc dữ liệu khách hàng. Không dùng installer trên máy có dịch vụ Samba/firewall hiện hữu mà chưa đánh giá migration.

## Windows client setup
- [Employee installation and daily usage](client-setup/README.md)
- Double-click `client-setup/install.cmd`, import individual VPN config, activate VPN, then run `connect-storage.cmd` as normal user.

## Web Portal Quản Trị
Xem [Web Portal](web-portal/README.md). Chạy `sudo bash web-portal/start.sh --lan --service` trên server (truy cập qua LAN `:8080` hoặc Admin VPN `http://10.10.10.1:8080`), đăng nhập trang `/login` bằng mật khẩu động theo ngày (`DDMMYYYY!@#`), cấp phát trọn gói Client Kit `.zip` tự lưu khóa Windows Credential Vault (`CredWriteW`) và phân quyền dự án tức thời không gián đoạn.

## Remote administration
Setup menu 11 → 2: XFCE + TeamViewer Host (optional, commercial license). See [Greenfield Setup](docs/GREENFIELD-SETUP.md#teamviewer-host-quản-trị-từ-xa-tùy-chọn).
