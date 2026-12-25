#!/bin/bash
# Nightly backup of the LAIF website: the database and everything uploaded.
# Run by cron as root (DEPLOY-VPS.md, step 11). Keeps the last 14 nights in
# /srv/backups; copy them off the server now and then, because a backup on
# the same server is lost with the server.
set -euo pipefail

DEST=/srv/backups
STAMP=$(date +%Y-%m-%d)
mkdir -p "$DEST"
chmod 700 "$DEST"

# The database, as SQL that phpMyAdmin or mysql can import.
mysqldump --single-transaction --routines laifdb | gzip > "$DEST/laifdb-$STAMP.sql.gz"

# Uploaded pictures, devotional pages and resources.
tar -czf "$DEST/uploads-$STAMP.tar.gz" -C /srv/laif/laif_app/static uploads

# The settings file(s) and the notification keys, so the server can be
# rebuilt exactly (lose the keys and every phone must turn the daily
# notification on again). Readable by root only: they hold the passwords.
for name in local_settings.py .env push_keys.json; do
    if [ -f "/srv/laif/$name" ]; then
        install -m 600 "/srv/laif/$name" "$DEST/settings-$STAMP-$name"
    fi
done

find "$DEST" -type f -mtime +14 -delete
