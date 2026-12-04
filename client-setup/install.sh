#!/usr/bin/env bash
set -euo pipefail
# Windows Git Bash launcher; native Windows users should use install.cmd.
case "$(uname -s)" in
    MINGW* | MSYS* | CYGWIN*) ;;
    *)
        echo 'Windows 10/11 required. Use install.cmd on Windows.'
        exit 1
        ;;
esac
cd "$(dirname "$0")"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w "$PWD/install.ps1")"
