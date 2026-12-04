#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo 'Use sudo'; exit 1; }
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || { echo 'Ubuntu 24.04 required'; exit 1; }
preflight(){ lsblk -o NAME,PATH,SIZE,MODEL,SERIAL,FSTYPE,MOUNTPOINTS; free -h; ip -br address; ip route; }
packages(){ bash scripts/packages.sh; systemctl disable --now smbd nmbd; }
samba(){ mountpoint -q /storage/projects; nft list table inet storage_guard >/dev/null; storage-admin --init; systemctl enable --now smbd; }
full(){ preflight; read -rp 'Dedicated fresh server, local console, backups ready? Type INSTALL: ' a; [[ $a == INSTALL ]] || return; packages; python3 scripts/storage.py; mountpoint -q /storage/projects; if ! mountpoint -q /archive; then echo 'Select archive in wizard (blank disk only)'; python3 scripts/storage.py; fi; mountpoint -q /archive; bash scripts/firewall.sh; samba; bash duckdns/install.sh; bash scripts/wireguard.sh; bash scripts/snapshot.sh; bash scripts/backup.sh; systemctl enable --now cockpit.socket; bash scripts/monitor.sh; read -rp 'Install XFCE desktop? [y/N] ' a; if [[ $a == y ]]; then apt-get install -y xfce4 lightdm; fi; bash scripts/ups.sh; bash scripts/verify.sh; }
while true; do
cat <<MENU
1 Packages  2 Disk wizard  3 Firewall  4 Samba  5 WireGuard
6 DuckDNS  7 Snapshots  8 Backup  9 Cockpit  10 XFCE
11 UPS  12 User/project admin  13 Verify  14 Guided full setup
15 Monitoring  16 Import pool  17 Restore to staging  18 Archive copy
19 Run backup now  20 Preflight  0 Exit
MENU
read -rp 'Select: ' n
case $n in
1) packages;; 2) python3 scripts/storage.py;; 3) bash scripts/firewall.sh;; 4) samba;; 5) bash scripts/wireguard.sh;; 6) bash duckdns/install.sh;; 7) bash scripts/snapshot.sh;; 8) bash scripts/backup.sh;; 9) systemctl enable --now cockpit.socket;; 10) apt-get install -y xfce4 lightdm;; 11) bash scripts/ups.sh;; 12) storage-admin;; 13) bash scripts/verify.sh;; 14) full;; 15) bash scripts/monitor.sh;; 16) bash scripts/recovery.sh;; 17) bash scripts/restore.sh;; 18) bash scripts/archive.sh;; 19) systemctl start storage-backup.service;; 20) preflight;; 0) exit;; esac
done
