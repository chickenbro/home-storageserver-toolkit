#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo 'Use sudo'; exit 1; }
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || { echo 'Ubuntu 24.04 required'; exit 1; }
while true; do
cat <<'MENU'
========== STORAGE OPERATIONS ==========
12. Quan ly nhan vien va du an
5. Quan ly VPN
13. Kiem tra he thong
19. Backup ngay
21. Xem lich va log backup
17. Khoi phuc thu
18. Luu tru archive
16. Import pool (recovery)
0. Thoat
MENU
read -rp 'Chon so: ' n || exit 0
[[ $n == 0 ]] && exit 0
set +e
(
 set -euo pipefail
 case "$n" in
 12) storage-admin;;
 5) bash scripts/wireguard.sh;;
 13) bash scripts/verify.sh;;
 19) systemctl start storage-backup.service;;
 21) systemctl list-timers storage-backup.timer; journalctl -u storage-backup.service -n 50 --no-pager;;
 17) bash scripts/restore.sh;;
 18) bash scripts/archive.sh;;
 16) bash scripts/recovery.sh;;
 *) echo 'Lua chon khong hop le'; exit 2;;
 esac
)
rc=$?
set -e
if ((rc)); then echo "LOI ($rc). Kiem tra thong bao ben tren."; fi
done
