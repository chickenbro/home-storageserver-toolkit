#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo 'Use sudo'; exit 1; }
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || { echo 'Ubuntu 24.04 required'; exit 1; }
preflight(){ lsblk -o NAME,PATH,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS; free -h; ip -br address; ip route; }
packages(){ bash scripts/packages.sh; systemctl disable --now smbd nmbd; }
samba(){ mountpoint -q /storage/projects; nft list table inet storage_guard >/dev/null; storage-admin --init; systemctl enable --now smbd; }
wizard() {
 local a
 echo 'CAI DAT MAY MOI - chi dung khi da sao luu du lieu.'
 read -rp 'Nhap INSTALL de bat dau: ' a
 [[ $a == INSTALL ]] || return 0
 preflight
 packages
 if ! mountpoint -q /storage/projects; then echo 'Chon mirror va 2 NVMe trong'; python3 scripts/storage.py; fi
 mountpoint -q /storage/projects
 if ! mountpoint -q /archive; then echo 'Chon archive va HDD trong'; python3 scripts/storage.py; fi
 mountpoint -q /archive
 bash scripts/firewall.sh
 samba
 bash duckdns/install.sh
 bash scripts/wireguard.sh
 bash scripts/snapshot.sh
 bash scripts/backup.sh
 systemctl enable --now cockpit.socket
 bash scripts/monitor.sh
 read -rp 'Cai giao dien desktop? [y/N] ' a
 if [[ $a == y ]]; then apt-get install -y xfce4 lightdm; fi
 bash scripts/ups.sh
 echo 'Tiep theo: menu 12 tao project/user, 19 backup, 17 restore, 13 kiem tra.'
}
while true; do
cat <<MENU
========== STORAGE SERVER ==========
14. Cai dat may moi (huong dan tu dong)
12. Quan ly nhan vien va du an
 5. Tao / thu hoi VPN
13. Kiem tra he thong
19. Backup ngay
17. Khoi phuc thu
------------------------------------
 1. Cai cong cu       2. Chon o dia
 3. Firewall         4. Samba
 6. DuckDNS          7. Snapshot
 8. Google Drive     9. Cockpit
10. Desktop         11. UPS
15. Giam sat        16. Import pool
18. Luu tru archive 20. Kiem tra phan cung
 0. Thoat
MENU
read -rp 'Chon so: ' n || exit 0
[[ $n == 0 ]] && exit 0
# Do not use a conditional around the strict subshell (Bash suppresses errexit).
set +e
(
 set -euo pipefail
 case $n in
 1) packages;; 2) python3 scripts/storage.py;; 3) bash scripts/firewall.sh;; 4) samba;;
 5) bash scripts/wireguard.sh;; 6) bash duckdns/install.sh;; 7) bash scripts/snapshot.sh;;
 8) bash scripts/backup.sh;; 9) systemctl enable --now cockpit.socket;;
 10) apt-get install -y xfce4 lightdm;; 11) bash scripts/ups.sh;; 12) storage-admin;;
 13) bash scripts/verify.sh;; 14) wizard;; 15) bash scripts/monitor.sh;;
 16) bash scripts/recovery.sh;; 17) bash scripts/restore.sh;; 18) bash scripts/archive.sh;;
 19) systemctl start storage-backup.service;; 20) preflight;;
 *) echo 'Lua chon khong hop le'; exit 2;; esac
)
rc=$?
set -e
if ((rc)); then echo "LOI ($rc). Kiem tra thong bao ben tren; khong tu dong xoa du lieu."; fi
done
