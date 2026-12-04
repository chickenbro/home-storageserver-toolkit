#!/bin/bash
set -euo pipefail
zpool import
read -rp 'Import existing pool by name or numeric ID (blank cancel): ' pool
[[ -n $pool ]] || exit 0
[[ $pool =~ ^[a-zA-Z0-9_-]+$ ]] || exit 1
zpool import "$pool"
zpool status
