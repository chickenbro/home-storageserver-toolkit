#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID == 0 ]] || { echo 'Use sudo'; exit 1; }
read -rsp 'Portal admin password (16+ characters): ' PORTAL_PASSWORD
echo
export PORTAL_PASSWORD
exec python3 server.py
