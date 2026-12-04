# 03 — Quản trị và vận hành

Chạy `sudo storage-admin` hoặc `operation.sh` menu 1. Role cố định: System Admin, Director, Project Manager, Designer, Viewer, Accountant, Backup Operator. Director RW mọi share; Designer/Project Manager RW project được gán, RO LIBRARY; Viewer RO project được gán và LIBRARY; Accountant RW FINANCE. System Admin/Backup Operator không tự có sudo hoặc SMB. Role cộng dồn, Director ưu tiên; RW gồm đọc, ghi, sửa đè (modify) và xóa trên cả file do thành viên RW khác tạo. Không có delegated project administration.

Tạo project trước (chọn số `1` nhập mã `PRJ001`, `2` `FINANCE`, `3` `LIBRARY` hoặc nhập trực tiếp ID), tạo user, chọn role bằng số, gán project, xem effective permissions. Reset password, disable/enable, reconcile có trong menu. Reconnect sau thay đổi quyền, kiểm tra phiên cũ bằng smbstatus. Offboarding: disable SMB (tự động đóng phiên `smbd` của tài khoản), kiểm tra lại phiên và revoke VPN riêng (`operation.sh` menu 2). State ở `/var/lib/toolkit/state.json`, group `st_*_rw/ro` và ACL kế thừa (`2770` + `0660/2770`). Không sửa state trực tiếp; reconcile đồng bộ lại group, ACL thư mục gốc và `smb.conf`.

Quota gồm snapshot; giữ pool dưới 80%. `operation.sh` menu 7 copy dự án offline sang archive, giữ bản gốc; kiểm tra output rsync checksum, backup và restore trước khi xóa thủ công. Archive chưa được export thành Samba share tự động.

Hằng ngày: xem backup (`operation.sh` menu 5) và health journal. Hằng tuần: kiểm tra zpool status, dung lượng, SMART, tài khoản. Hằng tháng: restore mẫu (`operation.sh` menu 6), kiểm tra scrub, cập nhật OS có maintenance window. UPS: `setup.sh` menu 12 USB HID, kiểm tra `upsc officeups@localhost`, chỉ enable shutdown sau xác nhận. Không test mất điện trên dữ liệu thật.
