FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y python3 samba smbclient acl restic rclone openssl && rm -rf /var/lib/apt/lists/*
COPY admin.py /usr/local/sbin/storage-admin
COPY docker-lab/backup.sh /usr/local/sbin/lab-backup
COPY web-portal/operations.py /usr/local/sbin/operations.py
COPY web-portal/server.py /usr/local/sbin/storage-portal.py
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /usr/local/sbin/lab-backup /entrypoint.sh /usr/local/sbin/storage-admin
ENV STORAGE_BACKEND=local
ENTRYPOINT ["/entrypoint.sh"]
