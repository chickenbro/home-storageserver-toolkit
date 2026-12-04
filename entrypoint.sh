#!/bin/bash
set -eu
mkdir -p /run/samba
for n in passwd group shadow gshadow; do
    if [ -f "/accounts/$n" ]; then
        cp -p "/accounts/$n" "/etc/$n"
    fi
done
storage-admin --init
exec smbd --foreground --no-process-group
