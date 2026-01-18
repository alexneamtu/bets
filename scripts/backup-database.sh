#!/bin/bash

set -e

# Configuration
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-bets}"
DB_USER="${DB_USER:-bets_user}"
BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS=30

# Create backup directory
mkdir -p "$BACKUP_DIR"

# Generate backup filename with timestamp
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/bets_backup_$TIMESTAMP.sql.gz"

echo "Starting database backup: $BACKUP_FILE"

# Create backup
PGPASSWORD="$DB_PASSWORD" pg_dump \
  -h "$DB_HOST" \
  -p "$DB_PORT" \
  -U "$DB_USER" \
  -d "$DB_NAME" \
  --format=custom \
  --compress=9 \
  --file="$BACKUP_FILE.tmp"

# Verify backup
if [ $? -eq 0 ]; then
  mv "$BACKUP_FILE.tmp" "$BACKUP_FILE"
  echo "Backup completed successfully: $BACKUP_FILE"

  # Calculate backup size
  SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
  echo "Backup size: $SIZE"
else
  echo "Backup failed!"
  rm -f "$BACKUP_FILE.tmp"
  exit 1
fi

# Upload to S3 (optional)
if [ -n "$AWS_S3_BUCKET" ]; then
  echo "Uploading to S3: s3://$AWS_S3_BUCKET/backups/"
  aws s3 cp "$BACKUP_FILE" "s3://$AWS_S3_BUCKET/backups/" \
    --storage-class STANDARD_IA
fi

# Clean up old backups (keep last 30 days)
echo "Cleaning up old backups (keeping last $RETENTION_DAYS days)"
find "$BACKUP_DIR" -name "bets_backup_*.sql.gz" -mtime +$RETENTION_DAYS -delete

echo "Backup process completed"
