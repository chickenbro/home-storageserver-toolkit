# Multi-role RBAC — 1.0.0

| Role | Assigned project | Other project | FINANCE | LIBRARY |
|---|---|---|---|---|
| System Admin | NONE | NONE | NONE | NONE |
| Director | RW | RW | RW | RW |
| Project Manager | RW | NONE | NONE | RO |
| Designer | RW | NONE | NONE | RO |
| Viewer | RO | NONE | NONE | RO |
| Accountant | NONE | NONE | RW | NONE |
| Backup Operator | NONE | NONE | NONE | NONE |

Multiple roles and project assignments can be selected by comma-separated numbers. Effective access is the maximum of all role grants (RW > RO > NONE); disabled accounts override every grant. Project assignments are account-wide, not per-role. System Admin and Backup Operator labels do not grant OS privileges. Removing a role recalculates access from remaining roles. Revoke VPN separately and verify active sessions.

Example: Designer + Viewer + Accountant, assigned PRJ001: PRJ001 RW, PRJ002 NONE, FINANCE RW, LIBRARY RO. Remove Designer: PRJ001 RO.

Menu 12 > 2 create user; 4 edit roles; 5 edit projects; 6 list effective permissions. Enter 3,4,6 to select Project Manager, Designer, Accountant. Enter 0 to cancel.
