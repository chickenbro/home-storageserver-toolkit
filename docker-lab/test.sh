#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
# Isolated project, no published ports, no host mounts.
p="storage-test-$$"
dc(){ docker compose -p "$p" -f docker-lab/test-compose.yaml "$@"; }
trap 'dc down -v >/dev/null 2>&1 || true' EXIT
dc up -d --build
for i in {1..30}; do
 if dc exec -T storage smbclient -L //127.0.0.1 -N >/dev/null 2>&1; then break; fi
 sleep 1
done
dc exec -T storage bash -s <<'TEST'
set -euo pipefail
python3 - <<'PY'
import sys
sys.path.insert(0,'/usr/local/sbin')
PY
printf '3\nPRJ001\n3\nPRJ002\n2\nlabdesigner\n4\nLabOnly123!\nLabOnly123!\n2\nlabviewer\n5\nLabOnly123!\nLabOnly123!\n5\n1\n1\n1\n5\n2\n1\n1\n0\n' | storage-admin
echo test >/tmp/lab-test.txt
smb(){ smbclient "//127.0.0.1/$1" -U "$2%LabOnly123!" -c "$3"; }
smb PRJ001 labdesigner 'put /tmp/lab-test.txt test.txt'
smb PRJ001 labviewer 'get test.txt /tmp/lab-read.txt'
cmp /tmp/lab-test.txt /tmp/lab-read.txt
if smb PRJ001 labviewer 'put /tmp/lab-test.txt denied.txt' >/tmp/deny 2>&1; then
 grep -q NT_STATUS_ACCESS_DENIED /tmp/deny || { cat /tmp/deny; exit 1; }
else grep -q NT_STATUS_ACCESS_DENIED /tmp/deny; fi
if smb PRJ002 labdesigner 'ls' >/tmp/deny 2>&1; then
 grep -q NT_STATUS_ACCESS_DENIED /tmp/deny || { cat /tmp/deny; exit 1; }
else grep -q NT_STATUS_ACCESS_DENIED /tmp/deny; fi
test ! -e /storage/projects/PRJ001/denied.txt
echo 'PASS: designer write, viewer read, viewer write denied, unassigned project denied'
TEST
