# Docker Lab
Cai Docker Desktop (Windows/macOS) hoac Docker Engine + Compose (Linux). Mo Git Bash/terminal tai repo:
```bash
bash docker-lab/lab.sh
```
Chon 1 de build, 2 de quan ly project/user, 3 de chay test RBAC tu dong trong project Docker rieng, 4 de test SMB, 6 de dung. Menu 7 xoa volume lab sau xac nhan.
Lab dung Samba that va ACL tren Docker volume, khong privileged, khong mount disk host. Port 1445 chi bind localhost; test SMB trong container, khong map Windows Explorer qua port 1445.
Khong mo phong ZFS, WireGuard, nftables, DuckDNS, UPS hoac full installer. Cac muc do can Ubuntu VM/may that. Docker Desktop Linux container mode required. Chua chay integration test trong moi truong tac gia.

## Backup Lab
Chon 1 de rebuild, sau do 9 de chon local volume hoac Google Drive test account. Google Drive remote labdrive, folder storage-backup-lab (khong dung production). Headless OAuth: chon No va chay lenh rclone authorize hien thi tren PC, copy token ve console. Nhap INIT chi khi repository moi. Backup, list snapshot, restore vao /lab-restore va check. Password/token luu trong volume backup; menu 7 xoa volume va secrets, khong xoa remote Drive. Luu secrets an toan truoc khi xoa. Menu 10 chay test local rieng, khong can Google account. Lab backup live files (dong CAD truoc), khong ZFS snapshot hay systemd timer, khong thay the production backup validation. Chua chay test thuc te.

## Windows client
Menu 11 optionally publishes localhost TCP445 instead of 1445 (Compose 2.24.4+). Use client-setup/connect-storage.cmd option 2 for native mapping if the port is available; otherwise menu 1 and client option 3 for the Docker SMB shell. No VPN needed. Do not disable Windows SMB services or firewall to force port binding.
