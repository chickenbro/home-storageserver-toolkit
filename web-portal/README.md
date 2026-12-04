# Local Storage Management Portal
Production: after setup, sudo bash web-portal/start.sh. Lab: bash docker-lab/lab.sh, menu 12. Open http://localhost:8080, username admin, unique password at least 16 characters. Keep terminal open. Localhost only; never expose HTTP externally.

## Features
- Dashboard, user/project management, multi-role/project assignments, password reset, disable/enable, effective permissions.
- Setup inventory and verification on production.
- VPN peer add/revoke/status on production; collect private client configuration from trusted console.
- Lab local/Google Drive repository initialization, backup, snapshots, integrity checks, staged restore.
- Production backup trigger/logs, snapshots, integrity checks, staged restore, archive copy.
- Background jobs with queued/running/completed/failed states and final output; refresh Jobs. History is in memory and lost on restart.
- Shared CLI state and RBAC lock. Do not run CLI backup or provisioning concurrently with portal jobs.

## Safety and limitations
Initial installation, disk formatting, firewall changes, Google OAuth enrollment and UPS configuration remain console-only. Use setup.sh or Lab menu 9 for OAuth. Lab does not emulate ZFS or systemd. Restore writes to a separate directory, never live storage; verify before copying back. No TLS, root-running local-only application; not approved for remote administration. Integration and security tests pending. No live streaming logs, persistent jobs, or graphical full setup wizard yet.
