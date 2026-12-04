FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y python3 samba smbclient acl restic rclone openssl procps && rm -rf /var/lib/apt/lists/*
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y iproute2 wireguard-tools qrencode && rm -rf /var/lib/apt/lists/*
COPY admin.py /usr/local/sbin/storage-admin
COPY docker-lab/backup.sh /usr/local/sbin/lab-backup
COPY docker-lab/vpn.sh /usr/local/sbin/lab-vpn
COPY web-portal/operations.py /usr/local/sbin/operations.py
COPY web-portal/onboarding.py /usr/local/sbin/onboarding.py
COPY web-portal/server.py /usr/local/sbin/storage-portal.py
COPY web-portal/static /usr/local/share/storage-portal/static
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /usr/local/sbin/lab-backup /usr/local/sbin/lab-vpn /entrypoint.sh /usr/local/sbin/storage-admin /usr/local/sbin/storage-portal.py
ENV STORAGE_BACKEND=local
ENTRYPOINT ["/entrypoint.sh"]
