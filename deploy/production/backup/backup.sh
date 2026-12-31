#!/bin/sh
# The read-back drains the whole stream, so a damaged end of file is noticed and gpg is not cut off early.
# One backup: dump, encrypt and upload in one stream (nothing unencrypted touches the disk), then read the copy back.
# Old copies are expired by a lifecycle rule on the storage bucket (see DEPLOY.md), so this script never removes any.
set -eu
set -o pipefail
stamp=$(date -u +%Y-%m-%d_%H%M%S)

encrypt() {
    gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --symmetric --cipher-algo AES256 3<<PASS
$BACKUP_PASSPHRASE
PASS
}
decrypt() {
    gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --decrypt 3<<PASS
$BACKUP_PASSPHRASE
PASS
}

db="$BACKUP_REMOTE/db/db_$stamp.dump.gpg"
PGPASSWORD="$DB_PASSWORD" pg_dump -h "$DB_HOST" -U "$DB_USER" -d "$DB_NAME" -Fc --no-owner --no-acl | encrypt | rclone rcat "$db"
rclone cat "$db" | decrypt | { pg_restore --list > /dev/null && cat > /dev/null; }
echo "[backup] stored and read back db_$stamp.dump.gpg"

# Uploads kept on this server's disk. With R2 storage they are already off the server and this folder is empty.
if [ -n "$(find /media-data -type f 2>/dev/null | head -n 1)" ]; then
    media="$BACKUP_REMOTE/media/media_$stamp.tar.gz.gpg"
    tar -czf - -C /media-data . | encrypt | rclone rcat "$media"
    rclone cat "$media" | decrypt | { tar -tzf - > /dev/null && cat > /dev/null; }
    echo "[backup] stored and read back media_$stamp.tar.gz.gpg"
fi

date -u > /state/last_success
echo "[backup] done"
