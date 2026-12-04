#!/usr/bin/env bash
set -u
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
cd "$(dirname "$0")/.."
command -v docker >/dev/null && docker compose version >/dev/null || {
    echo 'Cai Docker Desktop / Docker Compose truoc.'
    exit 1
}
LAB_PROJECT=${LAB_PROJECT_NAME:-storage-lab}
dc() { docker compose -p "$LAB_PROJECT" -f compose.yaml "$@"; }
dc_exec() {
    if [[ -t 0 ]]; then
        dc exec "$@"
    else
        dc exec -T "$@"
    fi
}
lab_running() {
    [[ -n $(dc ps -q storage 2>/dev/null) ]] && [[ $(docker inspect -f '{{.State.Running}}' "$(dc ps -q storage)" 2>/dev/null) == true ]]
}
need_lab() {
    if ! lab_running; then
        echo 'Lab chua chay. Chon 1 (hoac 11 tren Windows) de khoi dong truoc.'
        return 1
    fi
}
smb_test_menu() {
    need_lab || return 1
    local u p mode_sel
    mapfile -t users < <(dc exec -T storage python3 -c 'import json,pathlib; p=pathlib.Path("/var/lib/toolkit/state.json"); d=json.loads(p.read_text()) if p.exists() else {}; print("\n".join(sorted(d.get("users",{}))))')
    if ((${#users[@]} > 0)); then
        echo 'Danh sach user:'
        for i in "${!users[@]}"; do
            printf '%s. %s\n' "$((i + 1))" "${users[i]}"
        done
    fi
    read -rp 'Chon so user hoac nhap Username (0 huy): ' u_in || return 0
    [[ $u_in == 0 || -z $u_in ]] && return 0
    if [[ $u_in =~ ^[1-9][0-9]*$ ]] && ((u_in <= ${#users[@]})); then
        u=${users[u_in - 1]}
    else
        u=$u_in
    fi
    echo '1. Liet ke shares duoc phep thay (smbclient -L)'
    echo '2. Mo phien SMB tuong tac vao share'
    echo '0. Huy'
    read -rp 'Chon so: ' mode_sel || return 0
    case "$mode_sel" in
        1) dc_exec storage smbclient -L //127.0.0.1 -U "$u" ;;
        2)
            mapfile -t projs < <(dc exec -T storage python3 -c 'import json,pathlib; p=pathlib.Path("/var/lib/toolkit/state.json"); d=json.loads(p.read_text()) if p.exists() else {}; print("\n".join(d.get("projects",[])))')
            if ((${#projs[@]} > 0)); then
                echo 'Danh sach share:'
                for i in "${!projs[@]}"; do
                    printf '%s. %s\n' "$((i + 1))" "${projs[i]}"
                done
            fi
            read -rp 'Chon so share hoac nhap ten share (0 huy): ' p_in || return 0
            [[ $p_in == 0 || -z $p_in ]] && return 0
            if [[ $p_in =~ ^[1-9][0-9]*$ ]] && ((p_in <= ${#projs[@]})); then
                p=${projs[p_in - 1]}
            else
                p=${p_in^^}
            fi
            dc_exec storage smbclient "//127.0.0.1/$p" -U "$u"
            ;;
        *) return 0 ;;
    esac
}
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
13. Khoi dong Lab kem WireGuard VPN + Web Portal
0. Thoat
MENU
    read -rp 'Chon so: ' n || exit
    case "$n" in
        1) dc up -d --build ;;
        2) need_lab && dc_exec storage storage-admin ;;
        3) bash docker-lab/test.sh ;;
        4) smb_test_menu ;;
        5) dc logs --tail=100 storage ;;
        6) dc down ;;
        7)
            read -rp 'Nhap DELETE-LAB de xac nhan xoa toan bo volume lab (0 huy): ' a
            [[ $a == DELETE-LAB ]] && dc down -v
            ;;
        8) dc ps ;;
        9) need_lab && dc_exec storage lab-backup ;;
        10) bash docker-lab/test-backup.sh ;;
        11) dc -f docker-lab/windows-compose.yaml up -d --build ;;
        12)
            if [[ -z ${PORTAL_PASSWORD:-} ]]; then
                read -rsp 'Portal password (16+ characters): ' PORTAL_PASSWORD
                echo
            fi
            if ((${#PORTAL_PASSWORD} < 16)); then
                echo 'Mat khau Portal phai tu 16 ky tu tro len.'
                unset PORTAL_PASSWORD
                continue
            fi
            export PORTAL_PASSWORD
            dc -f docker-lab/portal-compose.yaml up -d --build || {
                unset PORTAL_PASSWORD
                continue
            }
            echo 'Web Portal dang chay tai http://localhost:8080 (user: admin)'
            unset PORTAL_PASSWORD
            ;;
        13)
            if [[ -z ${PORTAL_PASSWORD:-} ]]; then
                read -rsp 'Portal password (16+ characters): ' PORTAL_PASSWORD
                echo
            fi
            if ((${#PORTAL_PASSWORD} < 16)); then
                echo 'Mat khau Portal phai tu 16 ky tu tro len.'
                unset PORTAL_PASSWORD
                continue
            fi
            export PORTAL_PASSWORD
            dc -f docker-lab/portal-compose.yaml -f docker-lab/vpn-compose.yaml up -d --build || {
                unset PORTAL_PASSWORD
                continue
            }
            echo 'WireGuard VPN (wg0: 10.10.10.1, UDP 127.0.0.1:51820) + vpn-client + Web Portal (http://localhost:8080) dang chay!'
            unset PORTAL_PASSWORD
            ;;
        0) exit ;;
        *) echo 'Chon lai' ;;
    esac
done
