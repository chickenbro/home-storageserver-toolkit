# Docker Lab

Môi trường kiểm thử an toàn cho `home-storageserver-toolkit` dùng Samba SMB3 thật, POSIX ACL và Restic/Rclone trên các Docker volume cô lập. Cài Docker Desktop (Windows/macOS, chế độ Linux containers) hoặc Docker Engine + Compose v2 (Linux), sau đó chạy tại thư mục gốc repo:

```bash
bash docker-lab/lab.sh
```

## Menu điều khiển bằng số (`docker-lab/lab.sh`)

| Số | Chức năng | Ghi chú |
|---|---|---|
| `1` | Khởi động / build lab | Publish `127.0.0.1:1445->445` (loopback only), giữ dữ liệu trên 6 volume `storage-lab_*` |
| `2` | Quản lý user và project (`storage-admin`) | Tạo project (`1` `PRJ...`, `2` `FINANCE`, `3` `LIBRARY`), tạo user, gán/thu hồi nhiều role & project bằng số |
| `3` | Kiểm thử RBAC & persistence tự động (`test.sh`) | Chạy trên Compose project cô lập `storage-test-$$`, tự dọn volume test khi kết thúc |
| `4` | Test SMB bằng tài khoản | Chọn số user và share trực tiếp từ danh sách (`smbclient -L` hoặc phiên SMB tương tác) |
| `5` | Xem log Samba | `docker compose logs --tail=100 storage` |
| `6` | Dừng lab (giữ dữ liệu) | Dừng container, giữ nguyên toàn bộ dữ liệu, tài khoản, ACL và backup |
| `7` | Xóa lab và volume | Yêu cầu nhập `DELETE-LAB` trước khi xóa volume của `storage-lab` |
| `8` | Kiểm tra trạng thái | `docker compose ps` |
| `9` | Backup / Google Drive / Restore (`lab-backup`) | Chọn `1` Local Docker Volume hoặc `2` Google Drive `storage-backup-lab` (tách biệt hoàn toàn khỏi `storage-backup` production) |
| `10` | Kiểm thử backup tự động (`test-backup.sh`) | Kiểm thử Restic init, full/incremental backup, khôi phục nhiều phiên bản & file đã xóa, kiểm tra SHA-256 + POSIX ACL + recreate persistence |
| `11` | Khởi động Lab Windows SMB `445` | Dùng `docker-lab/windows-compose.yaml` (`127.0.0.1:445:445`, Compose 2.24.4+) cho Windows Explorer khi cổng 445 trống |
| `12` | Web Portal Admin (`http://localhost:8080`) | Dùng `docker-lab/portal-compose.yaml` (`127.0.0.1:8080:8080`), tự khởi chạy giao diện quản trị tương tác đầy đủ (`admin` + mật khẩu `>= 16` ký tự) |
| `13` | Khởi động Lab kèm WireGuard VPN + Web Portal | Dùng `docker-lab/vpn-compose.yaml` (`CAP_NET_ADMIN`, không `privileged`, `wg0: 10.10.10.1/24` trên `127.0.0.1:51820/udp` + container `vpn-client` split-tunnel `10.10.10.1/32`) |
| `0` | Thoát | Thoát menu |

## Chạy bộ kiểm thử tự động trực tiếp (CI / CLI)

```bash
python3 -m unittest discover -s tests -v
bash docker-lab/test.sh
bash docker-lab/test-backup.sh
bash docker-lab/test-portal.sh
bash docker-lab/test-vpn.sh
```

## Backup Lab & Google Drive (`storage-backup-lab`)
- Chọn menu `9` → `1` để kiểm thử Restic trên Docker volume `/lab-backup/repository`, hoặc `9` → `2` để kết nối tài khoản Google Drive test riêng (remote `labdrive`, thư mục `storage-backup-lab` — tuyệt đối không chạm tới repository production `storage-backup`).
- Khi chạy headless trong container: chọn `No` khi Rclone hỏi mở trình duyệt, chạy lệnh `rclone authorize "drive" ...` trên máy có trình duyệt, sau đó dán token vào console. Nhập `INIT` (hoặc `1`) chỉ khi tạo repository mới, trống.
- Menu khôi phục (`3`) cho phép chọn snapshot theo số thứ tự (`1..N`) hoặc nhập `latest` / Snapshot ID, khôi phục an toàn vào `/lab-restore/restore.*` mà không ghi đè dữ liệu live.

## Windows Client với Docker Lab
- Chạy `client-setup/install.cmd` → chọn `2` (`Docker Lab, no VPN required`).
- Chạy `client-setup/connect-storage.cmd`:
  - Chọn `3` (`Docker Lab SMB test shell fallback`) để mở phiên SMB tương tác ngay qua container mà không cần cổng `445` trên Windows.
  - Hoặc bật lab bằng menu `11` rồi chọn `2` (`Docker Lab native SMB, localhost port 445`) nếu cổng TCP `445` trên máy Windows chưa bị dịch vụ LanmanServer chiếm dụng (không tắt dịch vụ bảo mật/hệ thống của Windows để ép mở cổng).

## Phạm vi kiểm thử: Docker Lab vs Ubuntu Server / VM thật
- **Được kiểm chứng đầy đủ trong Docker Lab:** Samba SMB3 authentication, `access based share enum`, Linux groups & POSIX ACL (`2770` + `0660/2770` collaborative masks), toàn bộ 28 ô trong [RBAC Matrix](../docs/RBAC-MATRIX.md), gán/thu hồi nhiều role & project, khóa/mở khóa tài khoản, bảo toàn dữ liệu & tài khoản sau `restart` và `down`/`up` recreate, cùng mã hóa/khôi phục Restic (`local` & `storage-backup-lab`). Container chạy **không `privileged`**, không gắn thiết bị `/dev` hay ổ đĩa vật lý của máy host.
- **Yêu cầu Ubuntu Server 24.04 thật hoặc VM có đĩa ảo riêng:** `setup.sh` / `operation.sh` đầy đủ, nhận diện đĩa vật lý & tạo ZFS pool/dataset (`scripts/storage.py`), ZFS snapshot tự động với Sanoid (`scripts/snapshot.sh`) và private mount namespace backup (`scripts/backup-run.sh`), tường lửa `nftables` `storage_guard` (`scripts/firewall.sh`), WireGuard split-tunnel `wg0` (`scripts/wireguard.sh`), DuckDNS systemd timer (`duckdns/`), Cockpit, và tắt máy an toàn qua NUT USB HID UPS (`scripts/ups.sh`). Xem chi tiết tại [TEST-REPORT.md](TEST-REPORT.md).
