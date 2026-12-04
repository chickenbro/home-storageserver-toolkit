#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
command -v docker >/dev/null && docker compose version >/dev/null || { echo 'Cai Docker Desktop / Docker Compose truoc.'; exit 1; }
dc(){ docker compose -p storage-lab -f compose.yaml "$@"; }
while true; do
 cat <<'MENU'
===== DOCKER STORAGE LAB =====
1. Khoi dong / build lab
2. Quan ly user va project
3. Kiem thu RBAC tu dong (lab rieng)
4. Test SMB bang tai khoan
5. Xem log
6. Dung lab (giu du lieu)
7. Xoa lab va volume (mat du lieu lab)
8. Kiem tra trang thai
9. Backup / Google Drive / Restore
10. Kiem thu backup tu dong (lab rieng)
11. Khoi dong Lab Windows SMB 445 (neu port trong)
12. Web Portal (localhost:8080)
0. Thoat
MENU
 read -rp 'Chon so: ' n || exit
 case "$n" in
 1) dc up -d --build;;
 2) dc exec storage storage-admin;;
 3) bash docker-lab/test.sh;;
 4) read -rp 'Username: ' u; dc exec storage smbclient -L //127.0.0.1 -U "$u";;
 5) dc logs --tail=100 storage;;
 6) dc down;;
 7) read -rp 'Nhap DELETE-LAB: ' a; [[ $a == DELETE-LAB ]] && dc down -v;;
 8) dc ps;;
 9) dc exec storage lab-backup;;
 10) bash docker-lab/test-backup.sh;;
 11) dc -f docker-lab/windows-compose.yaml up -d --build;;
 12)
   dc -f docker-lab/portal-compose.yaml up -d --build || continue
   read -rsp 'Portal password (16+ characters): ' PORTAL_PASSWORD; echo
   export PORTAL_PASSWORD
   echo 'Open http://localhost:8080 (admin)'
   dc exec -e PORTAL_PASSWORD storage python3 /usr/local/sbin/storage-portal.py
   unset PORTAL_PASSWORD
   ;;
 0) exit;;
 *) echo 'Chon lai';;
 esac
done
