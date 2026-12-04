FROM ubuntu:24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y python3 samba smbclient acl && rm -rf /var/lib/apt/lists/*
COPY admin.py /usr/local/sbin/storage-admin
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh /usr/local/sbin/storage-admin
ENV STORAGE_BACKEND=local
ENTRYPOINT ["/entrypoint.sh"]
