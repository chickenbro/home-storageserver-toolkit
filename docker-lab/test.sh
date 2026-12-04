#!/usr/bin/env bash
set -euo pipefail
export PATH="/usr/local/bin:/opt/homebrew/bin:$PATH"
cd "$(dirname "$0")/.."
# Isolated Compose project, no published ports, no host disk bind mounts, non-privileged.
p="storage-test-$$"
dc() { docker compose -p "$p" -f docker-lab/test-compose.yaml "$@"; }
trap 'dc down -v >/dev/null 2>&1 || true' EXIT

wait_smb() {
    for _ in {1..30}; do
        if dc exec -T storage test -f /run/samba/smbd.pid && dc exec -T storage smbclient -L //127.0.0.1 -N >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    dc exec -T storage smbclient -L //127.0.0.1 -N >/dev/null 2>&1 || true
    test -n "$(dc ps -q storage)"
}

dc up -d --build
wait_smb

cid=$(dc ps -q storage)
test "$(docker inspect -f '{{.HostConfig.Privileged}}' "$cid")" = "false"
test "$(docker inspect -f '{{len .HostConfig.Devices}}' "$cid")" = "0"
test "$(docker inspect -f '{{len .HostConfig.PortBindings}}' "$cid")" = "0"
echo "PASS: container isolation verified (non-privileged, zero host devices, no host port exposure)"

dc exec -T storage bash -s <<'TEST'
set -euo pipefail

smb_ok() {
    local share=$1 user=$2 pass=$3 cmd=$4 out
    out=$(smbclient "//127.0.0.1/$share" -U "$user%$pass" -c "$cmd" 2>&1) || {
        echo "EXPECTED ALLOW FAILED ($user -> $share : $cmd): $out" >&2
        exit 1
    }
    if grep -Eq 'NT_STATUS_(ACCESS_DENIED|LOGON_FAILURE|ACCOUNT_DISABLED|BAD_NETWORK_NAME|MEDIA_WRITE_PROTECTED)' <<<"$out"; then
        echo "UNEXPECTED SMB ERROR ($user -> $share : $cmd): $out" >&2
        exit 1
    fi
}

smb_denied() {
    local share=$1 user=$2 pass=$3 cmd=$4 out
    out=$(smbclient "//127.0.0.1/$share" -U "$user%$pass" -c "$cmd" 2>&1 || true)
    grep -Eq 'NT_STATUS_(ACCESS_DENIED|LOGON_FAILURE|ACCOUNT_DISABLED|WRONG_PASSWORD)' <<<"$out" || {
        echo "EXPECTED DENY DID NOT TRIGGER ($user -> $share : $cmd): $out" >&2
        exit 1
    }
}

# 1. Interactive number-driven menu operation:
#    - List roles (1)
#    - Create projects by number: PRJ001 (3->1->1), PRJ002 (3->1->2), PRJ003 (3->1->3), FINANCE (3->2), LIBRARY (3->3)
#    - Create all 7 single-role users + 1 multi-role user (combo01 = Designer+Viewer+Accountant = 4,5,6)
#    - Multi-project assignment in one step (PRJ001,PRJ002 = 3,4 in sorted/project order -> check exact order!)
#      Note: db['projects'] order is insertion order: 1=PRJ001, 2=PRJ002, 3=PRJ003, 4=FINANCE, 5=LIBRARY
printf '%s\n' \
    1 \
    3 1 1 \
    3 1 2 \
    3 1 3 \
    3 2 \
    3 3 \
    2 sysadmin01 1 LabPass123! LabPass123! \
    2 director01 2 LabPass123! LabPass123! \
    2 pm01 3 LabPass123! LabPass123! \
    2 designer01 4 LabPass123! LabPass123! \
    2 viewer01 5 LabPass123! LabPass123! \
    2 acct01 6 LabPass123! LabPass123! \
    2 backup01 7 LabPass123! LabPass123! \
    2 combo01 4,5,6 LabPass123! LabPass123! \
    6 \
    12 \
    13 \
    0 | storage-admin >/tmp/menu-setup.log

grep -q '1. System Admin' /tmp/menu-setup.log
grep -q '7. Backup Operator' /tmp/menu-setup.log

# Assign projects via numbered menu:
# Sorted users: 1=acct01, 2=backup01, 3=combo01, 4=designer01, 5=director01, 6=pm01, 7=sysadmin01, 8=viewer01
# Projects list: 1=PRJ001, 2=PRJ002, 3=PRJ003, 4=FINANCE, 5=LIBRARY
# Actions: 1=Add, 2=Remove
printf '%s\n' \
    5 1 1,2 1 \
    5 2 1,2 1 \
    5 3 1 1 \
    5 4 1,2 1 \
    5 6 1,2 1 \
    5 7 1,2 1 \
    5 8 1,2 1 \
    6 \
    0 | storage-admin >/tmp/menu-assign.log

echo "PASS: number-driven menus created 5 shares and 8 users"

# 2. Password reset verification on viewer01 (sorted user #8)
printf '%s\n' 7 8 NewView123! NewView123! 0 | storage-admin >/dev/null
smb_denied PRJ001 viewer01 'LabPass123!' 'ls'
smb_ok PRJ001 viewer01 'NewView123!' 'ls'
printf '%s\n' 7 8 LabPass123! LabPass123! 0 | storage-admin >/dev/null
echo "PASS: password reset enforced over SMB"

# 3. Seed files & test Read, Write, Cross-User Modify (Overwrite), Rename, Subdir, and Delete
printf 'director-lib-v1\n' >/tmp/lib.txt
printf 'cad-v1-by-designer\n' >/tmp/v1.txt
printf 'cad-v2-modified-by-pm\n' >/tmp/v2.txt
printf 'finance-ledger-v1\n' >/tmp/fin.txt

# Director seeds LIBRARY and PRJ003 (unassigned project)
smb_ok LIBRARY director01 'LabPass123!' 'put /tmp/lib.txt blocks.dwg'
smb_ok PRJ003 director01 'LabPass123!' 'put /tmp/v1.txt secret.dwg'

# Designer writes root file + nested folder/file in PRJ001 & PRJ002
smb_ok PRJ001 designer01 'LabPass123!' 'put /tmp/v1.txt model.dwg; mkdir floor1; put /tmp/v1.txt floor1/plan.dwg'
smb_ok PRJ002 designer01 'LabPass123!' 'put /tmp/v1.txt prj2.dwg'

# PM (different RW user!) modifies/overwrites Designer's files, creates new nested file, renames & deletes
smb_ok PRJ001 pm01 'LabPass123!' 'put /tmp/v2.txt model.dwg; put /tmp/v2.txt floor1/plan.dwg; put /tmp/v2.txt floor1/temp.txt; rename floor1/temp.txt floor1/temp2.txt; del floor1/temp2.txt'

# Viewer reads modified root & nested files, matches exact content, and is denied write/modify/rename/delete
smb_ok PRJ001 viewer01 'LabPass123!' 'get model.dwg /tmp/got_model.dwg; get floor1/plan.dwg /tmp/got_plan.dwg'
cmp /tmp/v2.txt /tmp/got_model.dwg
cmp /tmp/v2.txt /tmp/got_plan.dwg
smb_denied PRJ001 viewer01 'LabPass123!' 'put /tmp/v1.txt hack.txt'
smb_denied PRJ001 viewer01 'LabPass123!' 'put /tmp/v1.txt model.dwg'
smb_denied PRJ001 viewer01 'LabPass123!' 'del model.dwg'
smb_denied PRJ001 viewer01 'LabPass123!' 'mkdir unauthorized_dir'
test ! -e /storage/projects/PRJ001/hack.txt
echo "PASS: read, write, cross-user modify, rename, and delete verified"

# 4. Validate ALL 28 cells (7 roles x 4 share scopes) of docs/RBAC-MATRIX.md
check_cell() {
    local user=$1 share=$2 expected=$3
    case "$expected" in
        NONE)
            smb_denied "$share" "$user" 'LabPass123!' 'ls'
            ;;
        RO)
            smb_ok "$share" "$user" 'LabPass123!' 'ls'
            smb_denied "$share" "$user" 'LabPass123!' "put /tmp/v1.txt ro_probe_${user}.txt"
            ;;
        RW)
            smb_ok "$share" "$user" 'LabPass123!' "put /tmp/v1.txt rw_probe_${user}.txt; del rw_probe_${user}.txt"
            ;;
    esac
}

# System Admin: NONE | NONE | NONE | NONE
check_cell sysadmin01 PRJ001 NONE
check_cell sysadmin01 PRJ003 NONE
check_cell sysadmin01 FINANCE NONE
check_cell sysadmin01 LIBRARY NONE

# Director: RW | RW | RW | RW
check_cell director01 PRJ001 RW
check_cell director01 PRJ003 RW
check_cell director01 FINANCE RW
check_cell director01 LIBRARY RW

# Project Manager: RW | NONE | NONE | RO
check_cell pm01 PRJ001 RW
check_cell pm01 PRJ003 NONE
check_cell pm01 FINANCE NONE
check_cell pm01 LIBRARY RO

# Designer: RW | NONE | NONE | RO
check_cell designer01 PRJ001 RW
check_cell designer01 PRJ003 NONE
check_cell designer01 FINANCE NONE
check_cell designer01 LIBRARY RO

# Viewer: RO | NONE | NONE | RO
check_cell viewer01 PRJ001 RO
check_cell viewer01 PRJ003 NONE
check_cell viewer01 FINANCE NONE
check_cell viewer01 LIBRARY RO

# Accountant: NONE | NONE | RW | NONE
check_cell acct01 PRJ001 NONE
check_cell acct01 PRJ003 NONE
check_cell acct01 FINANCE RW
check_cell acct01 LIBRARY NONE

# Backup Operator: NONE | NONE | NONE | NONE
check_cell backup01 PRJ001 NONE
check_cell backup01 PRJ003 NONE
check_cell backup01 FINANCE NONE
check_cell backup01 LIBRARY NONE

echo "PASS: all 28 RBAC-MATRIX cells validated over live SMB3"

# 5. Multi-role aggregation & Role/Project revocation
# combo01 currently has Designer+Viewer+Accountant on PRJ001 -> PRJ001=RW, PRJ002=NONE, FINANCE=RW, LIBRARY=RO
check_cell combo01 PRJ001 RW
check_cell combo01 PRJ002 NONE
check_cell combo01 FINANCE RW
check_cell combo01 LIBRARY RO

# Remove Designer (role #4) from combo01 (sorted user #3): menu 4 -> 3 -> 4 -> 2 (Remove)
printf '%s\n' 4 3 4 2 0 | storage-admin >/dev/null
check_cell combo01 PRJ001 RO
check_cell combo01 FINANCE RW
check_cell combo01 LIBRARY RO

# Revoke project PRJ002 (project #2) from designer01 (sorted user #4): menu 5 -> 4 -> 2 -> 2 (Remove)
printf '%s\n' 5 4 2 2 0 | storage-admin >/dev/null
check_cell designer01 PRJ002 NONE
check_cell designer01 PRJ001 RW
echo "PASS: multi-role aggregation, role downgrade, and project revocation verified"

# 6. Disabled user access denial & re-enable
# Disable designer01 (sorted user #4): menu 8 -> 4
printf '%s\n' 8 4 0 | storage-admin >/dev/null
smb_denied PRJ001 designer01 'LabPass123!' 'ls'
smb_denied LIBRARY designer01 'LabPass123!' 'ls'

# Re-enable designer01: menu 9 -> 4, and also disable acct01 (sorted user #1) to test disabled persistence!
printf '%s\n' 9 4 8 1 0 | storage-admin >/dev/null
check_cell designer01 PRJ001 RW
smb_denied FINANCE acct01 'LabPass123!' 'ls'
echo "PASS: disabled user denied and re-enabled user restored"

sha256sum /storage/projects/PRJ001/model.dwg /storage/projects/PRJ001/floor1/plan.dwg >/var/lib/toolkit/expected.sha256
TEST

# 7a. Persistence across container restart
dc restart storage
wait_smb
dc exec -T storage bash -euo pipefail -c '
sha256sum -c /var/lib/toolkit/expected.sha256
smbclient //127.0.0.1/PRJ001 -U "designer01%LabPass123!" -c "get model.dwg /tmp/after_restart.dwg" >/dev/null
out=$(smbclient //127.0.0.1/FINANCE -U "acct01%LabPass123!" -c "ls" 2>&1 || true)
grep -Eq "NT_STATUS_(ACCOUNT_DISABLED|LOGON_FAILURE|ACCESS_DENIED)" <<<"$out"
'
echo "PASS: data, accounts, disabled state, and permissions persisted across container restart"

# 7b. Persistence across full container destruction & recreation (keeping volumes)
dc down
dc up -d
wait_smb
dc exec -T storage bash -euo pipefail -c '
sha256sum -c /var/lib/toolkit/expected.sha256
printf "post-recreate-update\n" >/tmp/v3.txt
smbclient //127.0.0.1/PRJ001 -U "pm01%LabPass123!" -c "put /tmp/v3.txt model.dwg" >/dev/null
smbclient //127.0.0.1/PRJ001 -U "combo01%LabPass123!" -c "get model.dwg /tmp/combo_read.dwg" >/dev/null
cmp /tmp/v3.txt /tmp/combo_read.dwg
out_ro=$(smbclient //127.0.0.1/PRJ001 -U "combo01%LabPass123!" -c "del model.dwg" 2>&1 || true)
grep -q "NT_STATUS_ACCESS_DENIED" <<<"$out_ro"
out_dis=$(smbclient //127.0.0.1/FINANCE -U "acct01%LabPass123!" -c "ls" 2>&1 || true)
grep -Eq "NT_STATUS_(ACCOUNT_DISABLED|LOGON_FAILURE|ACCESS_DENIED)" <<<"$out_dis"
'
echo "PASS: data, accounts, ACLs, and RBAC state persisted across full container recreation"
