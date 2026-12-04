# Docker Lab
Cai Docker Desktop (Windows/macOS) hoac Docker Engine + Compose (Linux). Mo Git Bash/terminal tai repo:
```bash
bash docker-lab/lab.sh
```
Chon 1 de build, 2 de quan ly project/user, 3 de chay test RBAC tu dong trong project Docker rieng, 4 de test SMB, 6 de dung. Menu 7 xoa volume lab sau xac nhan.
Lab dung Samba that va ACL tren Docker volume, khong privileged, khong mount disk host. Port 1445 chi bind localhost; test SMB trong container, khong map Windows Explorer qua port 1445.
Khong mo phong ZFS, WireGuard, nftables, DuckDNS, UPS, Google Drive hoac full installer. Cac muc do can Ubuntu VM/may that. Docker Desktop Linux container mode required. Chua chay integration test trong moi truong tac gia.
