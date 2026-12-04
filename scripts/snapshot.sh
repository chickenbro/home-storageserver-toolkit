#!/bin/bash
set -euo pipefail
mkdir -p /etc/sanoid
[[ ! -f /etc/sanoid/sanoid.conf ]] || cp -a /etc/sanoid/sanoid.conf /etc/sanoid/sanoid.conf.bak
cat > /etc/sanoid/sanoid.conf <<EOF
[storage/projects]
use_template = production
 recursive = yes
[archive]
 use_template = production
 recursive = yes
[template_production]
 hourly = 24
 daily = 14
 monthly = 3
 autosnap = yes
 autoprune = yes
EOF
systemctl enable --now sanoid.timer
