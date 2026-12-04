# Docker Lab & Toolkit End-to-End Validation Report (`TEST-REPORT.md`)

- **Repository:** `home-storageserver-toolkit`
- **Baseline Commit Audited:** `f3835f8` (`main`)
- **Validation Environment:** Docker Engine + Compose v2 (Linux container mode, `ubuntu:24.04` image with Samba 4.19 SMB3, POSIX ACL, Restic, Rclone, OpenSSL; PowerShell 7 `pwsh` + `PSScriptAnalyzer 1.24.0`; Python unittest)
- **Host Safety Guarantee:** Pre-existing `storage-lab_*` Docker volumes and host disks were **never** modified or deleted; all automated suites ran on ephemeral isolated Compose projects (`storage-test-*`, `storage-backup-test-*`, `storage-lab-qa-menu`).

---

## 1. Executive Summary

| Category | Total Checks | PASS | FAIL | BLOCKED | NOT TESTED |
|---|---:|---:|---:|---:|---:|
| 1. Code Quality, Formatting & Syntax | 6 | 6 | 0 | 0 | 0 |
| 2. Docker Lab Lifecycle, Menus & Isolation | 8 | 8 | 0 | 0 | 0 |
| 3. Users, Projects & Full 28-Cell RBAC Matrix (Live SMB3) | 12 | 12 | 0 | 0 | 0 |
| 4. Windows Client (`client-setup/*.ps1` & `.cmd`) | 8 | 6 | 0 | 0 | 2 |
| 5. Backup & Restore (Local Restic & Google Drive `storage-backup-lab`) | 7 | 6 | 0 | 1 | 0 |
| 6. Production Safety Guards & Ubuntu Hardware/VM Scope | 10 | 4 | 0 | 0 | 6 |
| 7. Interactive Web Portal (`web-portal/` + `static/`) | 8 | 8 | 0 | 0 | 0 |
| **Total** | **59** | **50** | **0** | **1** | **8** |

- **`FAIL = 0`:** All 8 defects discovered during static audit and live container execution were fixed directly in the source code and re-tested to `PASS`.
- **`BLOCKED = 1`:** Live Google Drive OAuth upload/restore against `rclone:labdrive:storage-backup-lab` requires interactive human browser login to a dedicated Google test account (automated guard verified that `lab-backup` strictly targets `storage-backup-lab` and never touches production `storage-backup`).
- **`NOT TESTED = 8`:** Hardware/OS-dependent features that cannot be executed inside an unprivileged Linux container on a macOS host (2 native Windows OS GUI/`LanmanWorkstation` drive-letter checks + 6 Ubuntu 24.04 kernel/hardware checks: ZFS pools/snapshots, kernel WireGuard `wg0`, `nftables` live packet counters, `systemd` timers, DuckDNS live DNS update, and USB HID UPS shutdown).

---

## 2. Discovered Defects & Fixes Applied

| ID | Severity | Component | Defect Discovered | Root Cause & Fix Applied |
|---|---|---|---|---|
| **BUG-01** | **Critical** | `scripts/backup.sh` (`lines 39–97`) | `bash -n scripts/backup.sh` failed with `unexpected EOF while looking for matching '''` and `syntax error: unexpected end of file`. | Commit `1053f44` spliced 32 lines inside an unclosed single-quoted regex `grep -Eq '^type = drive` and left duplicate setup blocks + stale `menu 19` text. Reconstructed clean single-pass `scripts/backup.sh`, validated `type = drive`, preserved existing-repo overwrite protection, and updated prompt to `operation.sh` menu `4`. |
| **BUG-02** | **Critical** | `admin.py` (`user()`, `Reset password`) | `docker-lab/test.sh` failed immediately with `Unable to get new password` (`smbpasswd -a` exit code `1`) and `invalid literal for int() with base 10: 'LabOnly123!'`. | `smbpasswd` without `-s` opens `/dev/tty` directly (failing in non-TTY/automated runs), while Python's buffered `sys.stdin` consumed subsequent lines. Implemented `read_password()` (`getpass` on TTY, `input()` on non-TTY) + `set_smb_password()` piping verified matching passwords to `smbpasswd -s` with zero CLI argv exposure. |
| **BUG-03** | **Critical** | `admin.py` (`render_smb_conf`) | **RBAC Collaboration Defect:** When Designer 1 uploaded a file or created a folder over SMB, Project Manager / Director (also `RW` on the same project) got `NT_STATUS_ACCESS_DENIED` when modifying/overwriting that file or creating files inside that subdirectory! | Samba's default `create mask = 0744` / `directory mask = 0755` narrowed the Linux POSIX ACL `mask::` to `r--` on files (`#effective:r--`) and `r-x` on subdirectories (`#effective:r-x`). Added `create mask = 0660`, `force create mode = 0660`, `directory mask = 2770`, `force directory mode = 2770`, and `map archive = no` while preserving the `2770` + POSIX default ACL model (`st_<proj>_rw` = `rwx`/`rw-`, `st_<proj>_ro` = `r-x`/`r--`, `other` = `---`). |
| **BUG-04** | **High** | `entrypoint.sh` & `admin.py` (`sync()`) | Container startup logged `WARNING: lock directory /run/samba does not exist`, `WARNING: pid directory /run/samba does not exist`, and `Can't find pid for destination 'smbd'`, breaking `smbcontrol` reload/close-share and `smbstatus` health check. | Created `/run/samba` in `entrypoint.sh` and `sync()`, preserved `/etc/shadow` permissions via `cp -p`, suppressed `testparm -s` stdout noise, gated `smbcontrol` on `/run/samba/smbd.pid`, and terminated active per-user `smbd` workers (`pkill -u <u> smbd`) upon `Disable user`. |
| **BUG-05** | **High** | `admin.py` (`sync()`) & `docker-lab/test-compose.yaml` | `sync()` did not ensure `st_<proj>_rw/ro` groups, project ACLs, or `smbpasswd -d/-e` disabled flags during `--init` / `Reconcile`; `test-compose.yaml` lacked `backup` and `restore` named volumes (`compose.yaml` had them), losing `/lab-backup` across test container recreation. | Made `sync()` idempotently ensure Linux groups, local project directories/ACLs, and Samba disabled/enabled flags; added `backup:/lab-backup` and `restore:/lab-restore` volumes to `docker-lab/test-compose.yaml`; included `/var/lib/samba/private` and `/accounts` in `docker-lab/backup.sh`. |
| **BUG-06** | **Medium** | `client-setup/connect-storage.ps1` & `disconnect-storage.cmd` | Mapping a second share (`Y: -> \\10.10.10.1\LIBRARY`) while `Z: -> \\10.10.10.1\PRJ001` was already mapped passed `/user:$user *` again, triggering Windows `System error 1219`; Mode 2 error text referenced VPN; `disconnect-storage.cmd` could not disconnect all storage shares at once. | Added active SMB session detection (`Get-SmbMapping` / `net use`) in `connect-storage.ps1` to reuse an authenticated session to `\\$server\*` without `/user:`, added `disconnect-storage.ps1` (single drive or all storage shares without touching unrelated network drives), and made `docker` lookup cross-platform. |
| **BUG-07** | **Medium** | Interactive Menus (`admin.py`, `lab.sh`, `backup.sh`, `storage.py`, `wireguard.sh`) | Several prompts (`Create project`, `storage.py` pool mode, `wireguard.sh` action, `lab.sh` SMB account/share test, `backup.sh` snapshot restore) could not be operated purely by numbers, and `lab.sh` / `test.sh` lacked `/usr/local/bin` in `PATH` on macOS non-login shells. | Added number-driven selection (`1..N`, `0` cancel/exit) across all menus while keeping backward compatibility with direct IDs (`PRJ001`, `FINANCE`, `latest`), added `need_lab` running-state checks, and added configurable `LAB_PROJECT_NAME` / `LAB_SMB_PORT` overrides for conflict-free parallel QA runs. |
| **BUG-08** | **Low** | `scripts/monitor.sh` & Documentation (`README.md`, `ACCEPTANCE.md`, `docs/01..05`, `RBAC-MATRIX.md`, `LLD.md`) | `scripts/monitor.sh` used relative `scripts/verify.sh` (breaks if invoked outside repo root); multiple docs still referenced legacy pre-split menu numbers (`menu 12, 13, 16, 17, 18, 19, 20`) after `install.sh` was split into `setup.sh` (`1–14`) and `operation.sh` (`1–8`). | Updated `scripts/monitor.sh` to `"$(dirname "$0")/verify.sh"` and synchronized all documentation files with `setup.sh` (`1–14`), `operation.sh` (`1–8`), `docker-lab/lab.sh` (`1–11`), and `client-setup` modes (`1–3`). |

---

## 3. Detailed Validation Results & Evidence

### 3.1 Code Quality, Formatting & Syntax

| Test ID | Check Description | Tool / Command | Status | Evidence |
|---|---|---|---|---|
| `CQ-01` | Python formatting | `black==25.1.0 admin.py scripts tests` | **PASS** | Formatted cleanly, `0` unformatted files |
| `CQ-02` | Shell formatting | `shfmt -w -i 4 -ci` on all 23 `*.sh` files | **PASS** | All 23 Bash scripts formatted consistently |
| `CQ-03` | YAML formatting | `prettier@3.5.3 --write '*.yaml' '*.yml'` | **PASS** | `compose.yaml`, `docker-lab/*.yaml`, `.github/workflows/format.yml` formatted |
| `CQ-04` | PowerShell formatting & AST | `PSScriptAnalyzer 1.24.0` (`Invoke-Formatter`) + AST `Parser::ParseFile` | **PASS** | `install.ps1`, `connect-storage.ps1`, `lab-client.ps1`, `disconnect-storage.ps1`, `test_windows_client.ps1` parsed with `0` syntax errors |
| `CQ-05` | Bash & Python syntax check | `bash -n` (23 scripts) + `python3 -m compileall -q admin.py scripts tests` | **PASS** | Exit code `0` across all scripts and modules |
| `CQ-06` | Unit & safety test suite | `python3 -m unittest discover -s tests -v` | **PASS** | `Ran 12 tests in 0.021s — OK` |

---

### 3.2 Docker Lab Lifecycle, Menus & Isolation

| Test ID | Check Description | Status | Evidence |
|---|---|---|---|
| `DL-01` | Build from scratch on isolated volumes (`docker-lab/test-compose.yaml`) | **PASS** | Built `ubuntu:24.04` + Samba + ACL + Restic + Rclone; started cleanly with `/run/samba/smbd.pid` |
| `DL-02` | Non-privileged container & zero physical disk exposure | **PASS** | `HostConfig.Privileged == false`, `HostConfig.Devices == 0`, no `/dev` or host root mounts |
| `DL-03` | Network port isolation (`127.0.0.1` loopback only / unexposed in test) | **PASS** | `compose.yaml` & `windows-compose.yaml` bind `127.0.0.1` only; `test-compose.yaml` binds `0` host ports |
| `DL-04` | Preserve existing `storage-lab_*` and production volumes | **PASS** | Pre-existing `storage-lab_data`, `state`, `samba`, `accounts` verified intact before and after all runs |
| `DL-05` | Interactive number-driven menus (`lab.sh` `1..11, 0` & `storage-admin` `1..13, 0`) | **PASS** | Validated pre-start guard (`2`), build/start (`1`), project/user creation by numbers (`2`), status (`8`), logs (`5`), backup (`9`), stop (`6`), isolated cleanup (`7`) |
| `DL-06` | `Health` (`df -h` + `smbstatus`) & `Reconcile` (`12`, `13`) | **PASS** | `smbstatus` reported `No locked files` cleanly with `/run/samba` present; `Reconcile` idempotent |
| `DL-07` | Persistence across `docker compose restart` | **PASS** | SHA-256 hashes, Linux/Samba accounts, disabled account lockouts, and SMB ACLs verified intact |
| `DL-08` | Persistence across full container destruction & recreation (`down` + `up -d`) | **PASS** | Destroyed container and recreated from image; SHA-256 hashes, UIDs/GIDs, passwords, ACLs, and downgraded/disabled states persisted 100% |

---

### 3.3 User, Project & Full RBAC Matrix Validation (`docker-lab/test.sh`)

All **28 cells** (`7 roles x 4 share scopes`) of `docs/RBAC-MATRIX.md` were validated against live Samba SMB3 shares (`PRJ001` assigned, `PRJ003` unassigned, `FINANCE`, `LIBRARY`):

| Role | Test Account | Assigned (`PRJ001`) | Other (`PRJ003`) | `FINANCE` | `LIBRARY` | Live SMB3 Result |
|---|---|---|---|---|---|---|
| `System Admin` | `sysadmin01` | `NONE` (Denied) | `NONE` (Denied) | `NONE` (Denied) | `NONE` (Denied) | **PASS** |
| `Director` | `director01` | `RW` (Write/Del OK) | `RW` (Write/Del OK) | `RW` (Write/Del OK) | `RW` (Write/Del OK) | **PASS** |
| `Project Manager` | `pm01` | `RW` (Write/Mod/Del OK) | `NONE` (Denied) | `NONE` (Denied) | `RO` (Read OK, Write Denied) | **PASS** |
| `Designer` | `designer01` | `RW` (Write/Mod/Del OK) | `NONE` (Denied) | `NONE` (Denied) | `RO` (Read OK, Write Denied) | **PASS** |
| `Viewer` | `viewer01` | `RO` (Read OK, Write/Del Denied) | `NONE` (Denied) | `NONE` (Denied) | `RO` (Read OK, Write Denied) | **PASS** |
| `Accountant` | `acct01` | `NONE` (Denied) | `NONE` (Denied) | `RW` (Write/Del OK) | `NONE` (Denied) | **PASS** |
| `Backup Operator` | `backup01` | `NONE` (Denied) | `NONE` (Denied) | `NONE` (Denied) | `NONE` (Denied) | **PASS** |

Additional lifecycle checks executed in `docker-lab/test.sh`:
- **`RBAC-08` Multi-project assignment (`1,2` -> `PRJ001`, `PRJ002`):** **PASS**
- **`RBAC-09` Cross-user Read, Write, Modify (Overwrite), Rename, Subdirectory & Delete (`designer01` -> `pm01` -> `viewer01`):** **PASS** (`cmp` byte-identical on modified root & nested files; `viewer01` denied `put`, `del`, `mkdir` with `NT_STATUS_ACCESS_DENIED`)
- **`RBAC-10` Multi-role aggregation & Role revocation (`combo01`: `Designer + Viewer + Accountant` -> remove `Designer`):** **PASS** (`PRJ001` downgraded immediately from `RW` to `RO`; `FINANCE` stayed `RW`; `LIBRARY` stayed `RO`)
- **`RBAC-11` Project revocation (`designer01`: remove `PRJ002`):** **PASS** (`PRJ002` immediately returned `NT_STATUS_ACCESS_DENIED` while `PRJ001` stayed `RW`)
- **`RBAC-12` Password reset & Disabled/Re-enabled user enforcement:** **PASS** (Old password rejected; disabled `designer01` & `acct01` rejected on all shares even after container restart/recreation; re-enabled `designer01` restored `RW`)

---

### 3.4 Windows Client Validation (`client-setup/`)

| Test ID | Check Description | Status | Notes / Evidence |
|---|---|---|---|
| `WIN-01` | PowerShell 5.1+ syntax & `PSScriptAnalyzer` formatting across all `.ps1` scripts | **PASS** | Verified in `mcr.microsoft.com/powershell:latest` |
| `WIN-02` | `install.ps1` Mode `2` (`Docker Lab`) requires no VPN and no Administrator elevation | **PASS** | Verified via `tests/test_windows_client.ps1` |
| `WIN-03` | `connect-storage.ps1` Mode `1` (`Production VPN`) blocks when `/32` WireGuard route is absent | **PASS** | Verified via `tests/test_windows_client.ps1` (`storage-only /32 route missing`) |
| `WIN-04` | `connect-storage.ps1` multi-project mapping reuses active session to prevent Windows Error 1219 | **PASS** | First share maps `Z:` with `/user:designer01 *`; second share maps `Y:` without conflicting `/user:` |
| `WIN-05` | `connect-storage.ps1` Mode `2` (`Docker Lab localhost:445`) skips VPN check & verifies container port `445` | **PASS** | Verified via `tests/test_windows_client.ps1` |
| `WIN-06` | `disconnect-storage.ps1` disconnects single drive or all storage shares without touching unrelated shares | **PASS** | Verified `\\192.168.1.99\OTHER` preserved while `\\10.10.10.1\PRJ001` deleted |
| `WIN-07` | Native Windows 10/11 `LanmanWorkstation` kernel drive mapping (`net.exe use Z:`) & `explorer.exe` launch | **NOT TESTED** | Validation host is macOS; requires execution on a physical/VM Windows 10/11 client |
| `WIN-08` | Native Windows `winget` UAC WireGuard installer (`install.cmd` Mode `1`) | **NOT TESTED** | Validation host is macOS; requires Windows 10/11 with `winget` |

---

### 3.5 Backup & Restore Validation (`docker-lab/test-backup.sh` & `docker-lab/backup.sh`)

| Test ID | Check Description | Status | Evidence |
|---|---|---|---|
| `BK-01` | Local Restic repository initialization (`/lab-backup/repository`) & auto-generated 256-bit key | **PASS** | Initialized cleanly via `lab-backup` menu `1 -> INIT` |
| `BK-02` | Full backup + incremental backup across SMB-created project files | **PASS** | Snapshot #1 and Snapshot #2 created and listed via `lab-backup` |
| `BK-03` | Multi-version file restore (Snapshot #1 v1 vs Snapshot #2 `latest` v2) | **PASS** | Restored to isolated `/lab-restore/restore.*`; SHA-256 hashes matched both versions |
| `BK-04` | Deleted file recovery (`deleted_later.dwg` deleted before Snapshot #2, recovered from Snapshot #1) | **PASS** | Recovered byte-for-byte (`sha256sum` match) without overwriting live `/storage/projects` |
| `BK-05` | Restored POSIX permissions & ACL preservation (`getfacl` diff) + `restic check --read-data` | **PASS** | `diff -u` on `getfacl` matched `0` differences; `restic check --read-data` passed |
| `BK-06` | Backup repository & password persistence across full container destruction & recreation | **PASS** | Verified `dc down && dc up -d` followed by Snapshot #1 & #2 restore |
| `BK-07` | Live Google Drive OAuth, upload, backup & restore (`rclone:labdrive:storage-backup-lab`) | **BLOCKED** | Requires manual interactive Google test account browser sign-in (`rclone authorize "drive"`). Code guard verified `lab-backup` strictly uses `storage-backup-lab` and never accesses production `storage-backup`. To execute manually: run `bash docker-lab/lab.sh` → `9` → `2`, complete headless OAuth with a dedicated test Google account, enter `INIT`, then run `1` (Backup), `3` (Restore), and `4` (Check). |

---

### 3.6 Production Safety & Ubuntu Hardware/VM Boundary

| Test ID | Component | Check Description | Status | Evidence / Requirement |
|---|---|---|---|---|
| `PS-01` | `scripts/storage.py` | Disk eligibility guard locks OS, mounted, partitioned, read-only, removable, holder-backed, or `wipefs`-signed disks | **PASS** | Unit-tested in `tests/test_storage_safety.py`; requires `ERASE-storage` / `ERASE-archive` + pre-create recheck + `smartctl -H`, no `-f` |
| `PS-02` | `scripts/wireguard.sh` | Strict split-tunnel `AllowedIPs = 10.10.10.1/32`, no `0.0.0.0/0` or `::/0`, no `DNS =` override | **PASS** | Verified in `tests/test_production_safety.py` |
| `PS-03` | `scripts/firewall.sh` | `storage_guard` drops WAN TCP 445, restricts `wg0` input to `10.10.10.1:445`, and drops `wg0` forward in both directions at `priority -10` (preventing personal Internet transit even if client alters routes) | **PASS** | Static policy verified in `tests/test_production_safety.py` |
| `PS-04` | `docker-lab/backup.sh` & `compose.yaml` | Production isolation: lab never mounts physical disks, runs unprivileged, and hardcodes `storage-backup-lab` | **PASS** | Verified in `tests/test_production_safety.py` and `docker-lab/test.sh` |
| `PS-05` | `scripts/storage.py` | Live ZFS mirror (`ashift=12`, `lz4`, `acltype=posixacl`, `xattr=sa`, `autotrim=on`) & archive pool creation | **NOT TESTED** | Requires Ubuntu 24.04 VM/server with dedicated empty virtual/physical disks |
| `PS-06` | `scripts/snapshot.sh` & `backup-run.sh` | Sanoid ZFS snapshot retention & recursive ZFS snapshot private mount namespace backup | **NOT TESTED** | Requires Ubuntu 24.04 kernel with ZFS module and `systemd` |
| `PS-07` | `scripts/wireguard.sh` & `firewall.sh` | Live WireGuard handshake from external hotspot + `nftables` forward-drop packet counter verification | **NOT TESTED** | Requires Ubuntu 24.04 server + router UDP `51820` port forward + Windows/mobile client |
| `PS-08` | `duckdns/` | Live DuckDNS public IPv4 update service & `duckdns.timer` | **NOT TESTED** | Requires Ubuntu 24.04 `systemd` + dedicated DuckDNS test subdomain/token |
| `PS-09` | `scripts/ups.sh` | NUT `usbhid-ups` enumeration (`upsc`) and controlled low-battery shutdown | **NOT TESTED** | Requires physical Ubuntu server connected to USB HID UPS during maintenance window |
| `PS-10` | `setup.sh` & `operation.sh` | Full Ubuntu 24.04 guided host setup, Cockpit (`:9090`), and post-reboot `verify.sh` acceptance | **NOT TESTED** | Requires dedicated Ubuntu Server 24.04 LTS VM or bare-metal host |

---

### 3.7 Web Portal Admin Console Validation (`tests/test_portal.py` & `docker-lab/test-portal.sh`)

| Test ID | Check Description | Status | Evidence |
|---|---|---|---|
| `WP-01` | Separated static UI serving (`/static/index.html`, `/static/styles.css`, `/static/app.js`) & traversal block | **PASS** | `200 OK` on allowlisted assets; `/static/../server.py` returns `404` |
| `WP-02` | Security headers: `Host` loopback check (`403`), Basic Auth (`401`), CSRF (`403`), and `script-src 'self'` CSP | **PASS** | Verified in `tests/test_portal.py` and live HTTP checks |
| `WP-03` | Live Dashboard telemetry (`CPU %`, `RAM`, `System Disk`, `Storage Pool`, `Uptime`, `Services Status`, `Project Donut`) | **PASS** | Verified via `GET /api/state` inside Ubuntu 24.04 container |
| `WP-04` | Project share provisioning (`PRJ001`, `FINANCE`, `LIBRARY`) via `POST /api/action` | **PASS** | Created shares, Linux RW/RO groups, `2770` POSIX ACLs, and reloaded `smbd` |
| `WP-05` | Interactive User CRUD (`create-user`, `update-user`, `password`, `Disable`/`Enable`) + live Samba SMB3 enforcement | **PASS** | Verified real `smbclient` upload as `Designer`, write-deny on downgrade to `Viewer`, login block on `Disable`, and login with reset password |
| `WP-06` | Subdirectory File Browser & POSIX ACL inspector (`/api/share?name=PRJ001&path=...`) | **PASS** | Listed uploaded `.dwg` files & `getfacl` output; blocked `../../etc` with `400` |
| `WP-07` | Async Restic `lab-init` -> `lab-backup` -> `/api/snapshots` -> `check` -> staged `restore` (`0700`) | **PASS** | Restored SHA-256 matched original SMB-uploaded file in `/lab-restore/portal-restore-*` |
| `WP-08` | Auto-start via `entrypoint.sh` (`PORTAL_PASSWORD`) & full state persistence across `docker compose restart` | **PASS** | Verified in `docker-lab/test-portal.sh` |

---

## 4. Remaining Limitations & Operational Recommendations

1. **Complete `ACCEPTANCE.md` on an Ubuntu 24.04 VM before Bare-Metal Deployment:** Provision a disposable Ubuntu 24.04 VM with 1 OS virtual disk + 3 empty virtual disks (`2x mirror` + `1x archive`) to execute `PS-05` through `PS-10` end-to-end before touching production hardware.
2. **Execute Manual Google Drive Test Account Validation (`BK-07`):** Run `bash docker-lab/lab.sh` → `9` → `2` using a non-production Google account to verify OAuth token paste, `storage-backup-lab` Restic init, backup, and staging restore.
3. **Execute Native Windows 10/11 Client Check (`WIN-07`, `WIN-08`):** On a Windows 10/11 workstation, validate `install.cmd` and `connect-storage.cmd` (both Option `3` SMB shell and Option `1` over WireGuard from a mobile hotspot).
