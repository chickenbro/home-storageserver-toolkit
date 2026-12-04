#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
dc(){ docker compose -p "storage-backup-test-$$" -f docker-lab/test-compose.yaml "$@"; }
trap 'dc down -v >/dev/null 2>&1 || true' EXIT
dc up -d --build
dc exec -T storage bash -euo pipefail -c '
    d=$(mktemp -d)
    export RESTIC_REPOSITORY="$d/repo"
    export RESTIC_PASSWORD_FILE="$d/password"
    umask 077
    openssl rand -hex 32 > "$RESTIC_PASSWORD_FILE"
    mkdir -p "$d/source"
    printf "version one\n" > "$d/source/test.txt"
    cp "$d/source/test.txt" "$d/expected"
    restic init
    restic backup "$d/source"
    printf "version two\n" > "$d/source/test.txt"
    restic backup "$d/source"
    restic restore latest --target "$d/latest"
    cmp "$d/source/test.txt" "$d/latest$d/source/test.txt"
    first=$(restic snapshots --json | python3 -c "import json,sys; print(json.load(sys.stdin)[0][\"id\"])")
    restic restore "$first" --target "$d/first"
    cmp "$d/expected" "$d/first$d/source/test.txt"
    restic check --read-data
    echo "PASS: encrypted backup, two versions, restore, integrity"
'
