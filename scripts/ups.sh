#!/bin/bash
set -euo pipefail
nut-scanner -U || true
read -rp 'USB HID UPS connected and supported? Type USB (or skip): ' a
[[ $a == USB ]] || exit 0
umask 077
cp -a /etc/nut "/root/nut-backup-$(date +%s)"
pw=$(openssl rand -hex 24)
printf 'MODE=standalone\n' >/etc/nut/nut.conf
printf '[officeups]\n driver = usbhid-ups\n port = auto\n' >/etc/nut/ups.conf
printf '[monitor]\n password = %s\n upsmon primary\n' "$pw" >/etc/nut/upsd.users
printf 'MONITOR officeups@localhost 1 monitor %s primary\nMINSUPPLIES 1\nSHUTDOWNCMD "/sbin/shutdown -h +0"\nPOWERDOWNFLAG /etc/killpower\n' "$pw" >/etc/nut/upsmon.conf
chown root:nut /etc/nut/{ups.conf,upsd.users,upsmon.conf}; chmod 640 /etc/nut/{ups.conf,upsd.users,upsmon.conf}
systemctl restart nut-driver-enumerator.service
systemctl enable --now nut-server.service
systemctl restart nut-server.service
upsc officeups@localhost
read -rp 'Enable automatic low-battery shutdown? Type ENABLE: ' a
[[ $a == ENABLE ]] || exit 0
systemctl enable --now nut-monitor.service
