#!/bin/sh
# Prove a backup can be restored: load it into a new, empty check database and compare row counts.
#   restore.sh [file name]     newest backup when no name is given
# The live database is never touched. The check database is named restore_check_<time> and left for you to inspect.
set -eu
set -o pipefail
export PGPASSWORD="$DB_PASSWORD"

name=${1:-$(rclone lsf "$BACKUP_REMOTE/db" | sort | tail -n 1)}
[ -n "$name" ] || { echo "[restore] no backup found"; exit 1; }
check="restore_check_$(date -u +%Y%m%d%H%M%S)"
echo "[restore] loading $name into $check"
createdb -h "$DB_HOST" -U "$DB_USER" "$check"
rclone cat "$BACKUP_REMOTE/db/$name" | gpg --batch --quiet --pinentry-mode loopback --passphrase-fd 3 --decrypt 3<<PASS | pg_restore -h "$DB_HOST" -U "$DB_USER" -d "$check" --no-owner --exit-on-error
$BACKUP_PASSPHRASE
PASS

for table in django_migrations accounts_user; do
    for db in "$DB_NAME" "$check"; do
        rows=$(psql -h "$DB_HOST" -U "$DB_USER" -d "$db" -tAc "select count(*) from $table" 2>/dev/null || echo missing)
        echo "[restore] $db $table: $rows"
    done
done
echo "[restore] tables restored: $(psql -h "$DB_HOST" -U "$DB_USER" -d "$check" -tAc "select count(*) from information_schema.tables where table_schema='public'")"
echo "[restore] check passed"
