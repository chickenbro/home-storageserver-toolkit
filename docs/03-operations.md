# 03 — Quản trị và vận hành

Chạy `sudo storage-admin` hoặc menu 12. Role cố định: System Admin, Director, Project Manager, Designer, Viewer, Accountant, Backup Operator. Director RW mọi share; Designer/Project Manager RW project được gán, RO LIBRARY; Viewer RO project được gán và LIBRARY; Accountant RW FINANCE. System Admin/Backup Operator không tự có sudo hoặc SMB. Role cộng dồn, Director ưu tiên; RW gồm xóa. Không có delegated project administration.

Tạo project trước (PRJ001 hoặc FINANCE/LIBRARY), tạo user, chọn role bằng số, gán project, xem effective permissions. Reset password, disable/enable, reconcile có trong menu. Reconnect sau thay đổi quyền, kiểm tra phiên cũ bằng smbstatus. Offboarding: disable SMB, ngắt phiên còn hoạt động, revoke VPN. State ở /var/lib/toolkit/state.json, group st_*_rw/ro và ACL kế thừa. Không sửa state trực tiếp; reconcile không sửa mọi ACL drift. Nếu lỗi giữa chừng, kiểm tra Linux account, dataset, state trước retry.

Quota gồm snapshot; giữ pool dưới 80%. Menu 18 copy dự án offline sang archive, giữ bản gốc; kiểm tra output rsync checksum, backup và restore trước khi xóa thủ công. Archive chưa được export thành Samba share tự động.

Hằng ngày: xem backup và health journal. Hằng tuần: kiểm tra zpool status, dung lượng, SMART, tài khoản. Hằng tháng: restore mẫu, kiểm tra scrub, cập nhật OS có maintenance window. UPS: menu 11 USB HID, kiểm tra upsc officeups@localhost, chỉ enable shutdown sau xác nhận. Không test mất điện trên dữ liệu thật.
