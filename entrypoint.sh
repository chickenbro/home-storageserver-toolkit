#!/bin/bash
set -eu
for n in passwd group shadow gshadow; do if [ -f /accounts/$n ]; then cp /accounts/$n /etc/$n; fi; done
storage-admin --init
exec smbd --foreground --no-process-group
