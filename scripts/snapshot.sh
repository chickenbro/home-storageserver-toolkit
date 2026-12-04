#!/bin/bash
set -euo pipefail
mkdir -p /etc/sanoid
[[ ! -f /etc/sanoid/sanoid.conf ]] || cp -a /etc/sanoid/sanoid.conf /etc/sanoid/sanoid.conf.bak
{
    cat <<'EOF'
[storage/projects]
 use_template = production
 recursive = yes
EOF
    if zpool list -H archive >/dev/null 2>&1; then
        cat <<'EOF'
[archive]
 use_template = production
 recursive = yes
EOF
    fi
    cat <<'EOF'
[template_production]
 hourly = 24
 daily = 14
 monthly = 3
 autosnap = yes
 autoprune = yes
EOF
} >/etc/sanoid/sanoid.conf
systemctl enable --now sanoid.timer
sanoid --take-snapshots
