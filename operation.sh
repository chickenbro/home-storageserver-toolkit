#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || {
    echo 'Use sudo'
    exit 1
}
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || {
    echo 'Ubuntu 24.04 required'
    exit 1
}
while true; do
    cat <<'MENU'
========== STORAGE OPERATIONS ==========
1. Quan ly nhan vien va du an
2. Quan ly VPN
3. Kiem tra he thong
4. Backup ngay
5. Xem lich va log backup
6. Khoi phuc thu
7. Luu tru archive
8. Import pool (recovery)
0. Thoat
MENU
    read -rp 'Chon so: ' n || exit 0
    [[ $n == 0 ]] && exit 0
    set +e
    (
        set -euo pipefail
        case "$n" in
            1) storage-admin ;;
            2) bash scripts/wireguard.sh ;;
            3) bash scripts/verify.sh ;;
            4) systemctl start storage-backup.service ;;
            5)
                systemctl list-timers storage-backup.timer
                journalctl -u storage-backup.service -n 50 --no-pager
                ;;
            6) bash scripts/restore.sh ;;
            7) bash scripts/archive.sh ;;
            8) bash scripts/recovery.sh ;;
            *)
                echo 'Lua chon khong hop le'
                exit 2
                ;;
        esac
    )
    rc=$?
    set -e
    if ((rc)); then echo "LOI ($rc). Kiem tra thong bao ben tren."; fi
done
