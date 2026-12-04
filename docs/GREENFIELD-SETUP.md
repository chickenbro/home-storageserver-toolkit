# Greenfield Setup — Hướng dẫn từ A đến Z

> **Hai menu server:** `sudo bash setup.sh` (1–14) để cài đặt; `sudo bash operation.sh` (1–8) để vận hành. VPN: setup 6 hoặc operation 2. install.sh là wrapper cũ.

Version 1.0.0 | Ubuntu Server 24.04 LTS | Windows 10/11

Dành cho người lần đầu cài máy chủ. Thực hiện theo thứ tự, không bỏ qua điểm kiểm tra. Các IP, tên miền và tài khoản bên dưới chỉ là ví dụ. Cần người có kinh nghiệm hỗ trợ nếu không xác định được ổ đĩa hoặc cấu hình router. Toolkit chưa nghiệm thu trên máy thật.

## 01. Chuẩn bị
- Máy chủ i7-14700K, RAM 16GB (khuyến nghị 32GB), NVMe 500GB cài OS, 2 NVMe 2TB trống cho mirror, HDD 2TB trống cho archive.
- Màn hình, bàn phím, dây LAN, USB 8GB trở lên, máy Windows có Internet, UPS nếu có.
- Quyền quản trị router, tài khoản Google Drive của công ty, DuckDNS, quyền đọc GitHub private repo.
- Sao lưu mọi dữ liệu cũ sang thiết bị độc lập, mở thử file đã sao lưu. Nếu HDD đang chứa dữ liệu, KHÔNG chọn làm archive cho đến khi có kế hoạch migration và xác minh restore.
- Ghi serial từng ổ từ tem. Tắt máy, rút điện trước khi thao tác phần cứng. Nhờ kỹ thuật viên nếu không quen.
- Ví dụ LAN 192.168.1.0/24, router 192.168.1.1, server 192.168.1.50, admin PC 192.168.1.10. Phải thay theo mạng thực tế.

## 02. Tạo USB Ubuntu
1. Trên Windows tải Ubuntu Server 24.04 LTS ISO từ https://ubuntu.com/download/server (chọn đúng 24.04 LTS).
2. Tải Rufus từ https://rufus.ie, cắm USB không chứa dữ liệu cần giữ.
3. Mở Rufus, Device chọn đúng USB, Boot selection chọn ISO, GPT/UEFI nếu máy dùng UEFI, Start. Xác nhận chỉ xóa USB đã chọn.
4. Tắt server, nếu có thể ngắt các ổ dữ liệu để chỉ còn ổ OS 500GB. Cắm USB, màn hình, bàn phím và LAN.
5. Bật máy, vào boot menu (Gigabyte thường F12), chọn USB UEFI. Không đổi BIOS tùy tiện.

## 03. Cài Ubuntu
1. Chọn Try or Install Ubuntu Server, ngôn ngữ English, bàn phím phù hợp.
2. Network: dùng Ethernet DHCP, kiểm tra có IP. Proxy để trống nếu không dùng; mirror mặc định.
3. Storage: chọn đúng ổ OS 500GB theo model/serial, dùng entire disk chỉ trên ổ này. Không chọn NVMe 2TB hoặc HDD. Nếu không chắc, STOP.
4. Xác nhận partition chỉ trên OS disk. Tạo tên server storage-server, username ví dụ storageadmin, mật khẩu mạnh riêng. Ghi mật khẩu vào password manager.
5. Có thể chọn OpenSSH server để quản trị từ LAN; không mở SSH trên router. Không cần featured snaps.
6. Chờ cài xong, Reboot, rút USB khi được yêu cầu. Đăng nhập tại màn hình server (mật khẩu không hiện khi gõ).
7. Tắt máy bằng sudo poweroff, gắn lại ổ dữ liệu, bật máy. Không thao tác ổ khi máy đang chạy.

## 04. Cập nhật và kiểm tra máy
Gõ lần lượt tại console:
```bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y unzip curl
sudo timedatectl set-timezone Asia/Ho_Chi_Minh
ip -br address
ip route
lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS
free -h
```
Kỳ vọng: OS 500GB có partition và mount /; hai NVMe 2TB và HDD xuất hiện đúng serial. Nếu thiếu ổ hoặc không rõ serial, dừng. Reboot nếu cần: sudo reboot.

## 05. Cố định LAN IP và kiểm tra Internet
1. Trên PC văn phòng mở địa chỉ router (default gateway từ ip route), đăng nhập bằng tài khoản router.
2. Tìm DHCP Reservation / Static Lease; chọn MAC của server, gán IP chưa sử dụng (ví dụ 192.168.1.50). Gán IP cố định cho PC admin nếu dùng CIDR /32.
3. Reboot server, kiểm tra ip -br address và ping -c 3 1.1.1.1.
4. So sánh WAN IPv4 trong router với kết quả curl -4 https://api.ipify.org trên server. Nếu khác hoặc WAN thuộc 100.64.0.0/10/private range, hỏi ISP về public IPv4 hoặc double NAT. Không tiếp tục nghiệm thu remote khi chưa giải quyết.
5. Chưa mở port router ở bước này.

## 06. Tải toolkit
Trên PC đã đăng nhập GitHub, mở https://github.com/chickenbro/home-storageserver-toolkit, Code > Download ZIP. Copy ZIP vào USB riêng. Không cần cấp GitHub token cho nhân viên.
Trên Ubuntu cắm USB, dùng lsblk -f để nhận diện partition USB. Ví dụ /dev/sdb1 chỉ là minh họa, thay bằng partition thật:
```bash
sudo mkdir -p /mnt/toolkit-usb
sudo mount -o ro /dev/sdb1 /mnt/toolkit-usb
ls /mnt/toolkit-usb
mkdir -p ~/toolkit
unzip /mnt/toolkit-usb/home-storageserver-toolkit-main.zip -d ~/toolkit
sudo umount /mnt/toolkit-usb
cd ~/toolkit/home-storageserver-toolkit-main
sudo bash setup.sh
```
Nếu tên ZIP khác, thay đúng tên. Không format USB hoặc ổ nào để mount. Nếu USB không mount được, nhờ hỗ trợ. Có thể dùng git clone qua SSH đã được cấp quyền thay thế.

## 07. Cài server theo từng menu
Khuyến nghị từng mục thay vì menu 1 để dễ kiểm tra và khôi phục lỗi. Mỗi khi script thoát, chạy lại sudo bash setup.sh từ thư mục toolkit. Không chạy lại mục đã thành công nếu không cần.
| Thứ tự | Script | Menu | Thao tác |
|---|---|---|---|
| 1 | setup | 14 | Inventory |
| 2 | setup | 2 | Packages |
| 3 | setup | 3 | Mirror |
| 4 | setup | 3 | Archive |
| 5 | setup | 4 | Firewall |
| 6 | setup | 5 | Samba |
| 7 | setup | 7 | DuckDNS |
| 8 | setup | 6 | WireGuard |
| 9 | setup | 8 | Snapshot |
| 10 | setup | 9 | Google Drive |
| 11 | setup | 10, 13 | Cockpit, monitoring |
| 12 | setup | 11, 12 | Desktop, UPS |
| 13 | operation | 1 | Project và user |
| 14 | operation | 4, 6, 3 | Backup, restore, verify |

### 07.1 Disk wizard (nguy hiểm)
Menu setup 3 hiển thị số, path, size byte, model, serial, EMPTY/LOCKED. Chọn mirror, nhập hai số tương ứng NVMe 2TB đã xác minh. Kiểm tra PLAN và serial. Chỉ gõ ERASE-storage nếu cả hai ổ thực sự trống. Menu setup 3 lần nữa, chọn archive và đúng HDD trống, xác nhận ERASE-archive. Không dùng raidz1 cho cấu hình hai NVMe. Không chọn OS. Nếu LOCKED hoặc lỗi SMART, dừng, không wipe/force.
Kiểm tra ngoài menu (0 để thoát):
```bash
sudo zpool status
sudo zfs list
findmnt /storage/projects
findmnt /archive
```
Kỳ vọng storage ONLINE, mirror có hai thiết bị, archive ONLINE, cả hai mountpoint tồn tại. Archive một ổ không chịu lỗi. Giữ tổng dung lượng dưới 80%.

### 07.2 Firewall và Samba
Menu setup 4 nhập LAN CIDR thực tế (ví dụ 192.168.1.0/24), Admin CIDR (ví dụ 192.168.1.10/32), gõ APPLY tại console. Menu setup 5 khởi tạo Samba. Không dùng trên máy có firewall/Samba cũ chưa đánh giá.
Kiểm tra sudo nft list table inet storage_guard: wg0 chỉ TCP445 tới 10.10.10.1, drop input khác và forwarding. Không mở TCP445, SSH hoặc Cockpit ra Internet.

### 07.3 DuckDNS
Mở https://www.duckdns.org trên PC, đăng nhập, tạo tên duy nhất (ví dụ company-storage). Menu setup 7 nhập company-storage (không hậu tố) và token. Token là bí mật. Kiểm tra sudo journalctl -u duckdns.service -n 20; kỳ vọng update OK. Tên đầy đủ company-storage.duckdns.org.

### 07.4 WireGuard và router
Menu setup 6 khởi tạo wg0, chọn exit nếu chưa tạo peer. Router > Port Forwarding / Virtual Server: tạo UDP 51820 external -> IP LAN server, internal UDP 51820. Không dùng DMZ, không mở TCP445.
Menu setup 6 chọn add, nhập tên designer01-pc, octet 2 (peer tiếp theo 3, 4...), hostname DuckDNS đầy đủ. File /etc/wireguard/clients/designer01-pc.conf chứa private key. Không chia sẻ giữa nhân viên. Chọn N khi hỏi QR nếu không cần. Chuyển file bằng USB tin cậy hoặc kênh bảo mật; không đưa vào Git. Admin có thể copy vào USB riêng đã mount writable bằng sudo cp với đúng mountpoint, rồi umount. Không thay quyền cả thư mục WireGuard để lấy file.

### 07.5 Snapshots và Google Drive backup

1. Chọn menu setup 8 để bật snapshot, sau đó menu setup 9 > 1 để kết nối Google Drive mới (tên gdrive).
2. Dùng tài khoản Google chuyên dụng của công ty. Nếu có trình duyệt trên server, chọn Yes khi Rclone hỏi và đăng nhập Google, Allow.
3. Nếu server không có trình duyệt, chọn No. Trên PC Windows tải Rclone tại https://rclone.org/downloads/, giải nén, mở PowerShell tại thư mục chứa rclone.exe. Chạy lệnh rclone authorize mà server hiển thị (đổi rclone thành .\rclone.exe trên PowerShell). Đăng nhập Google trong browser, Allow, copy toàn bộ token theo hướng dẫn vào console server. Không gửi token qua chat.
4. Chọn No nếu không dùng Shared Drive. Script kiểm tra kết nối Google Drive. Nếu kết nối đã có, menu setup 9 > 2 và chọn số remote.
5. Nhập INIT chỉ khi tạo repository mới, trống. Script tạo thư mục storage-backup và bật timer 02:00 theo giờ server.
6. Chọn menu operation 4 để chạy backup ngay sau khi tạo project và file thử. Chọn menu operation 6 để restore thử, menu operation 3 để verify.

Lưu offline mật khẩu /etc/storage-backup/password và cấu hình /root/.config/rclone/rclone.conf (chứa token bí mật). Không đưa vào Git. Google Drive chứa repository Restic mã hóa, không phải file CAD mở trực tiếp. Theo dõi quota, retention chưa tự động prune. Không nghiệm thu nếu chưa backup và restore thành công.

### 07.6 Quản trị, desktop và UPS
Menu setup 10 bật Cockpit. Trên PC admin LAN mở https://IP-SERVER:9090; chứng chỉ tự ký cần xác minh với admin trước khi chấp nhận. Đăng nhập Linux admin. Menu setup 13 bật monitoring local journal. Menu setup 11 nếu muốn XFCE desktop local, không phải remote desktop cho nhân viên. Menu setup 12 chỉ với UPS USB HID hỗ trợ; nhập USB khi đã xác nhận, ENABLE chỉ sau kiểm tra upsc và chuẩn bị maintenance window. Không thử cắt điện trên dữ liệu thật.

## 08. Tạo project và nhân viên
Menu operation 1 mở storage-admin. Chọn theo tên hiển thị:
- Create project: PRJ001, PRJ002, FINANCE, LIBRARY tùy nhu cầu.
- Create user: designer01, chọn Designer bằng số, nhập mật khẩu Samba hai lần.
- Assign/remove project: chọn designer01, PRJ001, Add.
- List users and permissions: kiểm tra PRJ001 rw, PRJ002 none.
- Tạo viewer01 với Viewer và PRJ001; phải chỉ đọc.
Director RW mọi project; Accountant RW FINANCE; System Admin và Backup Operator không tự có SMB/sudo. Không dùng chung account. Tạo VPN peer riêng cho mỗi máy. Tạo bảng quản lý tên nhân viên, username, peer, project; không ghi password/private key vào bảng.

## 09. Cài máy nhân viên Windows
Admin gửi riêng thư mục client-setup (không cần toàn repo), file VPN cá nhân, username Samba và mật khẩu qua kênh bảo mật.
1. Giải nén thư mục, double-click `install.cmd`, chọn `1` (`Production`), chấp nhận UAC. Script cài WireGuard bằng winget. Nếu thiếu winget, cài Microsoft App Installer hoặc WireGuard từ https://www.wireguard.com/install/. Không cần cài Git Bash.
2. Mở WireGuard > Import tunnel(s) from file > chọn file .conf cá nhân. Kiểm tra AllowedIPs đúng 10.10.10.1/32, không DNS override.
3. Activate. Lần đầu thử từ hotspot điện thoại, không chỉ Wi-Fi văn phòng.
4. Double-click `connect-storage.cmd` (không Run as administrator), chọn `1` (`Production VPN`). Chọn hoặc nhập `PRJ001`, ổ `Z`, tài khoản `designer01`, mật khẩu khi được hỏi. Explorer mở `Z:`. Nếu map thêm dự án thứ hai (`PRJ002`, `LIBRARY`) sang ổ `Y:`, script tự tái sử dụng phiên SMB hiện hữu để tránh lỗi Windows 1219.
5. Mở CAD trên PC, tạo file thử trong Z:, lưu, đóng, mở lại. Viewer chỉ được đọc. Không dùng chung một file CAD đồng thời nếu phần mềm không hỗ trợ.
6. Hằng ngày bật VPN, chạy `connect-storage.cmd` (chọn `1`). Khi xong, lưu và đóng CAD, chạy `disconnect-storage.cmd` (chọn `1` nhập `Z`, hoặc chọn `2` để ngắt tất cả ổ lưu trữ), rồi Deactivate VPN.
Nếu ở văn phòng có thể map trực tiếp \\IP-LAN-SERVER\PRJ001 bằng Explorer > This PC > Map network drive; client script mặc định dùng VPN IP.

## 10. Kiểm tra Internet cá nhân
Trên Windows PowerShell, trước và sau Activate:
```powershell
curl.exe -4 https://api.ipify.org
Test-NetConnection 10.10.10.1 -Port 445
Get-NetRoute -AddressFamily IPv4
```
Public IP phải giống nhau trên cùng kết nối, SMB TcpTestSucceeded True khi VPN bật. Không có default route qua WireGuard. YouTube/Facebook đi trực tiếp. Admin xác minh firewall forward drop cả hai hướng và VPN không vào SSH/Cockpit. Nếu sai, không nghiệm thu.

## 11. Backup và restore thử
Tạo file test không nhạy cảm trong PRJ001. Đóng CAD. Menu operation 4 chạy backup đầu tiên, chờ xong. Kiểm tra:
```bash
sudo journalctl -u storage-backup.service -n 100
sudo systemctl list-timers storage-backup.timer
```
Menu operation 6 chọn snapshot ID từ danh sách, nhập đường dẫn file trong snapshot (ví dụ /run/storage-backup-view/storage_projects_PRJ001/test.txt; kiểm tra tên thật bằng restic ls sau khi nạp env). Restore vào /var/tmp/storage-restore.*; không ghi đè live. So sánh sha256sum và getfacl của file gốc và file restore. Nếu backup/restore lỗi, chưa đưa dữ liệu thật vào.

## 12. Nghiệm thu và bàn giao
Menu operation 3, kiểm tra từng PASS/FAIL. Reboot server, thử lại VPN từ hotspot, LAN SMB, deny project, viewer write deny, Internet direct, backup timer, pool health. Thử 5–8 người với file CAD mẫu và đo thời gian mở/lưu; WAN phụ thuộc băng thông/latency. Không dùng Revit Central Model qua WAN SMB nếu không được hỗ trợ. Hoàn thành ACCEPTANCE.md.
- [ ] OS, serial, mirror và archive xác minh.
- [ ] Firewall sau reboot; chỉ UDP51820 public.
- [ ] User/project ACL và revoke VPN/SMB thử.
- [ ] Backup thành công, restore hash/ACL đúng.
- [ ] Internet cá nhân không qua VPN.
- [ ] Benchmark CAD và UPS nếu có.
- [ ] Bàn giao tài khoản admin, recovery secrets offline, router và lịch bảo trì.

## 13. Khi có lỗi
| Hiện tượng | Hành động |
|---|---|
| Không thấy ổ hoặc LOCKED | Dừng, kiểm tra serial; không format |
| VPN không handshake | Kiểm tra DuckDNS, WAN IP, CGNAT, UDP forward |
| VPN bật nhưng không map | Kiểm tra TCP445, username, project, route /32 |
| Windows error 1219 | Đóng file, ngắt mapping tới cùng server, dùng cùng identity |
| Backup lỗi | Xem journal, kiểm tra Drive quota/OAuth/mountpoint |
| Menu thoát | Ghi lỗi, chạy lại installer và chỉ chọn bước cần sửa |
| Mất kết nối admin | Dùng console tại server, không mở firewall toàn bộ |

Không đưa dữ liệu sản xuất vào trước khi nghiệm thu. Hướng dẫn này không thay thế hỗ trợ kỹ thuật ở các bước phá hủy dữ liệu, router đặc thù hoặc lỗi phần cứng. Giao diện Ubuntu/router/rclone có thể khác theo phiên bản.

### TeamViewer Host (quản trị từ xa, tùy chọn)

Trên Ubuntu 24.04 amd64, chạy `sudo bash setup.sh` → 11 → 2 (XFCE + TeamViewer Host), hoặc Web Portal → Guided Setup → TeamViewer Host → Run → xác nhận. Chọn 11 → 1 nếu chỉ cần XFCE. Docker Lab không cài TeamViewer.

Sau khi cài, đăng nhập desktop bằng tài khoản Linux admin (không phải root), mở TeamViewer Host, chấp nhận điều khoản và gán thiết bị vào tài khoản TeamViewer của công ty. Bật MFA, Easy Access chỉ cho tài khoản quản trị được phép, giới hạn allowlist và tắt mật khẩu ngẫu nhiên nếu không cần. Không lưu thông tin đăng nhập vào Git. Cần giấy phép thương mại phù hợp. Không bật auto-login desktop và không mở port router cho TeamViewer. WireGuard của nhân viên vẫn chỉ dùng SMB.

Kiểm tra `systemctl is-active teamviewerd`, kết nối từ mạng ngoài, reboot và kiểm tra lại truy cập tại màn hình đăng nhập. Portal vẫn chỉ localhost:8080; mở browser trên desktop từ phiên TeamViewer. Nếu không cần remote admin, không cài Host hoặc chạy `sudo systemctl disable --now teamviewerd`. Việc gán tài khoản và kiểm thử thực tế phải làm thủ công.
