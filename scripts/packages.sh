#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]]
apt-get update
apt-get install -y python3 samba smbclient acl zfsutils-linux sanoid wireguard nftables restic rclone smartmontools nvme-cli nut cockpit sysstat fio iperf3 qrencode curl openssl ca-certificates rsync
install -m 755 "$(dirname "$0")/../admin.py" /usr/local/sbin/storage-admin
echo 'Read GUIDE.md before initializing storage.'
