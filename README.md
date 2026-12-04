# Home Storage Server Toolkit

> **Hai menu server:** `sudo bash setup.sh` (1–14) để cài đặt; `sudo bash operation.sh` (1–8) để vận hành. VPN: setup 6 hoặc operation 2. install.sh là wrapper cũ.

Bộ cài đặt tương tác cho Ubuntu Server 24.04 LTS chuyên dụng, phục vụ 5–8 người dùng CAD/3D. Baseline toolkit v5; tài liệu được chuẩn hóa. Chưa nghiệm thu trên phần cứng thật.

## Bắt đầu
**Cài đặt từ máy trắng hoặc chưa có kinh nghiệm:** [Greenfield Setup — hướng dẫn tiếng Việt từ A đến Z](docs/GREENFIELD-SETUP.md).

1. Đọc [hướng dẫn triển khai](GUIDE.md) và [an toàn ổ đĩa](docs/01-disk-safety.md).
2. Sao lưu dữ liệu cũ, chuẩn bị console trực tiếp, DuckDNS, Google Drive và quyền router.
3. Chạy `sudo bash setup.sh`, chọn 20 để inventory, sau đó 14 để guided setup.
4. Chọn 19 chạy backup đầu tiên, 17 restore thử, 13 kiểm tra hệ thống.
5. Hoàn thành [checklist nghiệm thu](ACCEPTANCE.md) trước khi đưa dữ liệu thật vào.

## Tài liệu
- [HLD — Kiến trúc tổng thể và remote users](docs/architecture/HLD.md)
- [LLD — Network, storage và remote file flow](docs/architecture/LLD.md)
- [01 — Disk safety](docs/01-disk-safety.md)
- [02 — Network, VPN và Windows](docs/02-network.md)
- [03 — Quản trị người dùng và dự án](docs/03-operations.md)
- [04 — Backup và DR](docs/04-backup-dr.md)
- [05 — Kiểm thử, giới hạn và troubleshooting](docs/05-validation.md)
- [Hướng dẫn tổng thể](GUIDE.md)

Không commit token, mật khẩu, private key hoặc dữ liệu khách hàng. Không dùng installer trên máy có dịch vụ Samba/firewall hiện hữu mà chưa đánh giá migration.

## Windows client setup
- [Employee installation and daily usage](client-setup/README.md)
- Double-click `client-setup/install.cmd`, import individual VPN config, activate VPN, then run `connect-storage.cmd` as normal user.

## Local Web Portal
See [Web Portal](web-portal/README.md). Docker Lab menu 12, or sudo bash web-portal/start.sh on the server. Localhost:8080 only; MVP, testing pending.
