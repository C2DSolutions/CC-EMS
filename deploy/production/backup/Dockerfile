# Nightly encrypted backups of the database (and local uploads), copied off the server with rclone.
FROM postgres:16-alpine
RUN apk add --no-cache gnupg rclone tzdata
COPY backup.sh restore.sh start.sh /usr/local/bin/
# Line endings: scripts edited on Windows must still run.
RUN sed -i 's/\r$//' /usr/local/bin/backup.sh /usr/local/bin/restore.sh /usr/local/bin/start.sh \
    && chmod +x /usr/local/bin/backup.sh /usr/local/bin/restore.sh /usr/local/bin/start.sh
ENTRYPOINT ["/usr/local/bin/start.sh"]
