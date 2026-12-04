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
preflight() {
    lsblk -o NAME,PATH,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS
    free -h
    ip -br address
    ip route
}
packages() {
    bash scripts/packages.sh
    systemctl disable --now smbd nmbd
}
samba() {
    mountpoint -q /storage/projects
    nft list table inet storage_guard >/dev/null
    storage-admin --init
    systemctl enable --now smbd
}
desktop() {
    local choice
    echo '1. XFCE Desktop'
    echo '2. XFCE + TeamViewer Host (commercial license required for business)'
    echo '0. Skip'
    read -rp 'Chon so: ' choice
    case "$choice" in
        1) bash scripts/desktop.sh --desktop-only ;;
        2) bash scripts/desktop.sh --teamviewer ;;
        0) return 0 ;;
        *) echo 'Lua chon khong hop le'; return 2 ;;
    esac
}
wizard() {
    local a
    echo 'CAI DAT MAY MOI - chi dung khi da sao luu du lieu.'
    read -rp 'Nhap INSTALL de bat dau: ' a
    [[ $a == INSTALL ]] || return 0
    preflight
    packages
    if ! mountpoint -q /storage/projects; then
        echo 'Chon mirror va 2 NVMe trong'
        python3 scripts/storage.py
    fi
    mountpoint -q /storage/projects
    if ! mountpoint -q /archive; then
        echo 'Chon archive va HDD trong'
        python3 scripts/storage.py
    fi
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
    if [[ $a == y ]]; then desktop; fi
    bash scripts/ups.sh
    echo 'Tiep theo: sudo bash operation.sh (menu 1, 4, 6, 3).'
}
while true; do
    cat <<'MENU'
========== STORAGE SETUP ==========
1. Cai dat may moi
2. Cai cong cu
3. Chon o dia
4. Firewall
5. Samba
6. WireGuard
7. DuckDNS
8. Snapshot
9. Google Drive
10. Cockpit
11. Desktop / TeamViewer Host
12. UPS
13. Giam sat
14. Kiem tra phan cung
0. Thoat
MENU
    read -rp 'Chon so: ' n || exit 0
    [[ $n == 0 ]] && exit 0
    set +e
    (
        set -euo pipefail
        case "$n" in
            2) packages ;; 3) python3 scripts/storage.py ;; 4) bash scripts/firewall.sh ;; 5) samba ;;
            6) bash scripts/wireguard.sh ;; 7) bash duckdns/install.sh ;; 8) bash scripts/snapshot.sh ;;
            9) bash scripts/backup.sh ;; 10) systemctl enable --now cockpit.socket ;;
            11) desktop ;; 12) bash scripts/ups.sh ;;
            1) wizard ;; 13) bash scripts/monitor.sh ;; 14) preflight ;;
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
