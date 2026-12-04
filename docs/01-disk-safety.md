# 01 — Disk safety

## Inventory và lựa chọn
Chạy `setup.sh` menu 14 và đối chiếu `lsblk -o NAME,PATH,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS` với tem ổ. `setup.sh` menu 3 liệt kê thiết bị, serial, kích thước byte, trạng thái EMPTY/LOCKED và partition con. Chỉ whole disk có serial, không removable/read-only, không partition, filesystem, mount, holder hay wipefs signature và có by-id mới được chọn. Đây là guard bảo thủ, không chứng minh ổ hoàn toàn không chứa dữ liệu. Nếu inventory bất thường hoặc không nhận diện được OS, dừng.

Chọn `1` (`mirror`) rồi nhập ID của đúng hai NVMe trống; chọn `3` (`archive`) chọn HDD trống; `2` (`raidz1`) cần ba ổ trống, không dùng cho cấu hình đã chốt. Kiểm tra PLAN, serial và dung lượng. `ERASE-storage` hoặc `ERASE-archive` là xác nhận phá hủy dữ liệu. Wizard kiểm tra lại identity và SMART trước zpool create, không dùng force. Không chọn ổ OS dù được đánh dấu EMPTY do lỗi nhận diện. Không có chức năng wipe disk cũ.

## Kiểm tra
```bash
sudo zpool status -P
sudo zfs list
findmnt /storage/projects
findmnt /archive
sudo nvme list
```
Nếu pool tồn tại, wizard không tạo lại. Nếu pool đã tạo nhưng dataset thiếu, kiểm tra mountpoint và pool trước khi tạo dataset thủ công; không format lại. HDD có dữ liệu cần migration riêng với bản sao đã restore thử. `operation.sh` menu 8 import pool hiện hữu, không force. Nếu cần thay SSD lỗi, xác minh serial/by-id, backup trước, dùng `zpool replace storage OLD NEW` với đúng thiết bị, theo dõi `zpool status` đến khi resilver hoàn tất. Không tháo đồng thời hai ổ. Không mô phỏng lỗi trên dữ liệu thật.
