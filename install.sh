#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
echo 'Installer moved to setup.sh; daily operations: operation.sh.'
exec bash setup.sh "$@"
