# 04 — Backup và disaster recovery

`setup.sh` menu 8 cấu hình Sanoid hourly 24, daily 14, monthly 3 cho storage/projects và archive. `setup.sh` menu 9 tạo kết nối Google Drive (`gdrive`), kiểm tra kết nối và xác nhận `INIT` chỉ cho repository mới, trống (`storage-backup`). Restic password sinh tự động ở /etc/storage-backup/password; lưu offline cùng thông tin remote, OAuth recovery, thông tin disk và UID/GID. Không mất password: không thể giải mã backup nếu mất.

Timer chạy 02:00 theo timezone máy; kiểm tra timedatectl. `operation.sh` menu 4 chạy backup ngay. Script yêu cầu cả hai mountpoint, tạo recursive ZFS snapshot, bind từng dataset vào namespace riêng /run/storage-backup-view, backup cùng state/config/account files, chạy restic check. Đóng CAD trước backup để nhất quán ứng dụng. Config được đọc live. Retention Restic chưa tự động cấu hình; lập lịch riêng sau khi kiểm tra dung lượng Drive, ví dụ `restic forget --keep-daily 14 --keep-weekly 8 --keep-monthly 12 --prune` với đúng repo và credentials. Không coi Google Drive là immutable backup; giữ thêm bản offline độc lập.

```bash
sudo journalctl -u storage-backup.service -n 100
sudo systemctl list-timers storage-backup.timer
```
`operation.sh` menu 6 liệt kê snapshots, nhập ID và đường dẫn trong snapshot, restore vào /var/tmp/storage-restore.* mode 700. Kiểm tra dung lượng staging trước restore, so sánh sha256sum và ACL; không ghi đè live. Dataset names được flatten (storage_projects_PRJ001). Không khôi phục toàn bộ /etc/passwd hoặc shadow mù quáng trên OS mới.

DR: mất OS/mainboard → cài Ubuntu tương thích ZFS, import pool bằng `operation.sh` menu 8, kiểm tra mountpoints, phục hồi UID/GID, Samba private state, toolkit state, config và secrets có kiểm soát trước khi mở SMB. Mất pool → tạo pool mới trên disk đã xác minh, restore staging, kiểm tra ACL và copy sang dataset đích. RPO mục tiêu 24h nếu backup thành công; RTO phụ thuộc dữ liệu và băng thông, không cam kết. Không xóa snapshot/backup duy nhất trong quá trình phục hồi.
