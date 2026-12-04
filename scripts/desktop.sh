#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Run as root'; exit 1; }
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || { echo 'Ubuntu 24.04 required'; exit 1; }
[[ ${STORAGE_BACKEND:-} != local && ! -e /.dockerenv && ! -e /run/.containerenv ]] || { echo 'Host only'; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y xfce4 xfce4-terminal dbus-x11 lightdm lightdm-gtk-greeter
install -d -m 755 /etc/lightdm/lightdm.conf.d
cat >/etc/lightdm/lightdm.conf.d/60-xfce.conf <<'EOF'
[Seat:*]
user-session=xfce
greeter-session=lightdm-gtk-greeter
EOF
if [[ ${1:-} == --desktop-only ]]; then exit 0; fi
[[ ${1:-} == --teamviewer ]] || { echo 'Use --desktop-only or --teamviewer'; exit 2; }
[[ $(dpkg --print-architecture) == amd64 ]] || { echo 'TeamViewer installer requires amd64'; exit 1; }
apt-get install -y ca-certificates curl
if ! dpkg-query -W -f='${Status}' teamviewer-host 2>/dev/null | grep -qx 'install ok installed'; then
    tmp=$(mktemp -d)
    trap 'rm -rf -- "$tmp"' EXIT
    chmod 755 "$tmp"
    curl --fail --show-error --silent --location --proto '=https' --proto-redir '=https' --output "$tmp/teamviewer-host.deb" https://download.teamviewer.com/download/linux/teamviewer-host_amd64.deb
    chmod 644 "$tmp/teamviewer-host.deb"
    [[ $(dpkg-deb -f "$tmp/teamviewer-host.deb" Package) == teamviewer-host ]]
    [[ $(dpkg-deb -f "$tmp/teamviewer-host.deb" Architecture) == amd64 ]]
    apt-get install -y "$tmp/teamviewer-host.deb"
fi
systemctl enable --now teamviewerd.service
echo 'Open TeamViewer Host locally as the desktop admin; assign the company account and enable MFA. No router port forwarding required.'
