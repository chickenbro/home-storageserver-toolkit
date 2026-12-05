#!/usr/bin/env bash
set -euo pipefail
lsblk -o NAME,FSTYPE,LABEL,SIZE,MOUNTPOINTS
findmnt -S /dev/sda1
systemctl is-active smbd
testparm -s --section-name=old-disk
