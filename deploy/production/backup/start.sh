#!/bin/sh
# Back up once when there is no recent backup, then every night at BACKUP_HOUR (UTC).
set -eu
: "${BACKUP_PASSPHRASE:?set BACKUP_PASSPHRASE in .env}"
: "${BACKUP_REMOTE:?set BACKUP_REMOTE in .env}"
mkdir -p /state
echo "0 ${BACKUP_HOUR:-21} * * * /usr/local/bin/backup.sh > /proc/1/fd/1 2>&1" | crontab -
if [ -z "$(find /state/last_success -mmin -1440 2>/dev/null)" ]; then
    /usr/local/bin/backup.sh || echo "[backup] first backup FAILED"
fi
exec crond -f -l 8
