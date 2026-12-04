#!/bin/bash
set -euo pipefail
mountpoint -q /archive
mountpoint -q /storage/projects
ls -1 /storage/projects
read -rp 'Project ID to COPY to archive: ' p
[[ $p =~ ^PRJ[0-9]{3,8}$ && -d /storage/projects/$p && ! -e /archive/$p ]] || exit 1
read -rp 'Confirm project is offline; type COPY: ' a
[[ $a == COPY ]] || exit 0
rsync -aHAX --numeric-ids /storage/projects/"$p" /archive/
rsync -aHAXnc --numeric-ids /storage/projects/"$p"/ /archive/"$p"/
echo 'Original retained. Verify backup and restore before manual removal.'
