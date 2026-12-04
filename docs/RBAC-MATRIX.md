# Multi-role RBAC — 1.1.0

| Role | Assigned project | Other project | FINANCE | LIBRARY |
|---|---|---|---|---|
| System Admin | NONE | NONE | NONE | NONE |
| Director | RW | RW | RW | RW |
| Project Manager | RW | NONE | NONE | RO |
| Designer | RW | NONE | NONE | RO |
| Viewer | RO | NONE | NONE | RO |
| Accountant | NONE | NONE | RW | NONE |
| Backup Operator | NONE | NONE | NONE | NONE |

Multiple roles and project assignments can be selected by comma-separated numbers. Effective access is the maximum of all role grants (`RW > RO > NONE`); disabled accounts override every grant. Project assignments are account-wide, not per-role. `System Admin` and `Backup Operator` labels do not grant OS or SMB privileges. Removing a role or project recalculates access immediately from remaining grants. Revoke VPN separately and verify active sessions.

## Filesystem & Samba Enforcement Model
- Each share maps to two Linux groups: `st_<project>_rw` and `st_<project>_ro` (lowercase).
- Share root directory owns `root:st_<project>_rw` with setgid mode `2770`, explicit ACL `g:st_<project>_ro:rx`, and default POSIX ACL `u::rwx,g::rwx,g:st_<project>_ro:rx,o::---`.
- Samba enforces `valid users = @st_<project>_rw @st_<project>_ro`, `read only = yes`, `write list = @st_<project>_rw`, `inherit acls = yes`, `create mask = 0660`, `force create mode = 0660`, `directory mask = 2770`, `force directory mode = 2770`, and `map archive = no` so multiple `RW` collaborators (`Director`, `Project Manager`, `Designer`) can read, write, modify/overwrite, rename, and delete shared files and nested subdirectories without narrowing the POSIX ACL mask, while `RO` users (`Viewer`, or `Designer`/`Project Manager` on `LIBRARY`) remain strictly read-only.

## Example
`Designer + Viewer + Accountant`, assigned `PRJ001`: `PRJ001` = `RW`, `PRJ002` = `NONE`, `FINANCE` = `RW`, `LIBRARY` = `RO`. Remove `Designer`: `PRJ001` downgrades to `RO` while `FINANCE` remains `RW` and `LIBRARY` remains `RO`.

## Menu Reference (`operation.sh` > Menu 1 / `docker-lab/lab.sh` > Menu 2)
`1` list roles; `2` create user; `3` create project (select `1` standard `PRJ...`, `2` `FINANCE`, `3` `LIBRARY`, or enter ID directly); `4` assign/remove role; `5` assign/remove project; `6` list users and effective permissions; `7` reset password; `8` disable user; `9` enable user; `12` health; `13` reconcile; `0` cancel/exit. Enter `3,4,6` to select `Project Manager`, `Designer`, `Accountant` in one step.
