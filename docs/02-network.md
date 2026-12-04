# 02 — Network, DuckDNS, WireGuard và Windows

1. Đặt DHCP reservation cho server. Xác minh WAN IP router là public IPv4, so sánh với IP public bên ngoài; CGNAT/double NAT cần ISP hoặc phương án VPN khác.
2. `setup.sh` menu 4: nhập LAN CIDR thật (ví dụ 192.168.1.0/24) và admin CIDR hẹp (ví dụ 192.168.1.10/32). Chỉ APPLY từ console. Script tạo table storage_guard, default drop, cho TCP445 từ LAN/VPN, UDP51820, SSH/Cockpit từ admin. Review các firewall khác; không tự flush toàn bộ ruleset.
3. Tạo subdomain tại https://www.duckdns.org. `setup.sh` menu 7 nhập tên không có hậu tố và token. Kiểm tra `sudo journalctl -u duckdns.service -n 20` và `systemctl list-timers duckdns.timer`. Token nằm trong /etc/duckdns/credentials, mode 600. Không đưa vào Git.
4. Router forward UDP51820 tới LAN IP server. Không forward TCP445, SSH, Cockpit hay RDP.
5. `setup.sh` menu 6 (hoặc `operation.sh` menu 2) khởi tạo wg0 (10.10.10.1/24), chọn `1` (`add`), tên thiết bị, octet 2–254 duy nhất và hostname DuckDNS. File client nằm tại /etc/wireguard/clients/NAME.conf. Chuyển file an toàn, không gửi public. QR chứa private key. Mỗi thiết bị một peer.
6. Windows cài WireGuard qua `client-setup/install.cmd` (chọn `1`) hoặc từ https://www.wireguard.com/install/ và import config. AllowedIPs chỉ 10.10.10.1/32, internet vẫn đi trực tiếp. Test từ hotspot, `Test-NetConnection 10.10.10.1 -Port 445`, chạy `connect-storage.cmd` (chọn `1`) để map `\\10.10.10.1\PRJ001` bằng tài khoản Samba. LAN dùng IP LAN server. Nếu IP đổi, reconnect để phân giải DNS mới.
7. Thu hồi peer bằng `operation.sh` menu 2 chọn `2` (`revoke`); kiểm tra `sudo wg show`. Thu hồi SMB riêng. Không coi VPN peer là quyền truy cập project.

Cockpit https://LAN-IP:9090 chỉ từ admin CIDR. XFCE là desktop local; installer không cài XRDP. Không mở GUI ra Internet.
