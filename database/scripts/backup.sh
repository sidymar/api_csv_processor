#!/bin/bash
# database/scripts/backup.sh - Database Backup Script

set -e  # Exit on any error

# Configuration
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-trips_db}"
DB_USER="${DB_USER:-trips_user}"
DB_PASSWORD="${DB_PASSWORD:-trips_password}"

# Backup configuration
BACKUP_DIR="${BACKUP_DIR:-./backups}"
BACKUP_FILENAME="trips_db_backup_$(date +%Y%m%d_%H%M%S).sql"
BACKUP_PATH="$BACKUP_DIR/$BACKUP_FILENAME"

# S3 configuration (optional)
S3_BUCKET="${S3_BUCKET:-}"
AWS_REGION="${AWS_REGION:-us-east-1}"

# Retention policy
RETENTION_DAYS="${RETENTION_DAYS:-30}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')] $1${NC}"
}

warn() {
    echo -e "${YELLOW}[$(date +'%Y-%m-%d %H:%M:%S')] WARNING: $1${NC}"
}

error() {
    echo -e "${RED}[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $1${NC}"
    exit 1
}

# Function to check if required tools are installed
check_dependencies() {
    log "Checking dependencies..."

    if ! command -v pg_dump &> /dev/null; then
        error "pg_dump is not installed. Please install postgresql-client."
    fi

    if ! command -v gzip &> /dev/null; then
        error "gzip is not installed."
    fi

    if [[ -n "$S3_BUCKET" ]] && ! command -v aws &> /dev/null; then
        error "AWS CLI is not installed but S3_BUCKET is configured."
    fi

    log "Dependencies check passed."
}

# Function to create backup directory
create_backup_dir() {
    if [[ ! -d "$BACKUP_DIR" ]]; then
        log "Creating backup directory: $BACKUP_DIR"
        mkdir -p "$BACKUP_DIR"
    fi
}

# Function to test database connection
test_connection() {
    log "Testing database connection..."

    export PGPASSWORD="$DB_PASSWORD"

    if ! pg_isready -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" &> /dev/null; then
        error "Cannot connect to database at $DB_HOST:$DB_PORT"
    fi

    log "Database connection successful."
}

# Function to get database size
get_db_size() {
    export PGPASSWORD="$DB_PASSWORD"

    local size=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c "
        SELECT pg_size_pretty(pg_database_size('$DB_NAME'));
    " | xargs)

    echo "$size"
}

# Function to create backup
create_backup() {
    log "Starting database backup..."
    log "Database size: $(get_db_size)"

    export PGPASSWORD="$DB_PASSWORD"

    # Create backup with compression
    if pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
        --verbose \
        --no-owner \
        --no-privileges \
        --create \
        --clean \
        --if-exists \
        | gzip > "${BACKUP_PATH}.gz"; then

        log "Backup created successfully: ${BACKUP_PATH}.gz"

        # Get backup file size
        local backup_size=$(du -h "${BACKUP_PATH}.gz" | cut -f1)
        log "Backup file size: $backup_size"

    else
        error "Failed to create backup"
    fi
}

# Function to create schema-only backup
create_schema_backup() {
    log "Creating schema-only backup..."

    export PGPASSWORD="$DB_PASSWORD"

    local schema_backup="$BACKUP_DIR/trips_db_schema_$(date +%Y%m%d_%H%M%S).sql"

    if pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
        --schema-only \
        --verbose \
        --no-owner \
        --no-privileges \
        > "$schema_backup"; then

        log "Schema backup created: $schema_backup"
    else
        warn "Failed to create schema backup"
    fi
}

# Function to upload to S3
upload_to_s3() {
    if [[ -z "$S3_BUCKET" ]]; then
        log "S3_BUCKET not configured, skipping upload."
        return 0
    fi

    log "Uploading backup to S3..."

    local s3_path="s3://$S3_BUCKET/database-backups/$(basename ${BACKUP_PATH}.gz)"

    if aws s3 cp "${BACKUP_PATH}.gz" "$s3_path" --region "$AWS_REGION"; then
        log "Backup uploaded to S3: $s3_path"

        # Set lifecycle policy if not exists
        aws s3api put-bucket-lifecycle-configuration \
            --bucket "$S3_BUCKET" \
            --lifecycle-configuration file://<(cat <<EOF
{
    "Rules": [
        {
            "ID": "database-backup-lifecycle",
            "Status": "Enabled",
            "Filter": {
                "Prefix": "database-backups/"
            },
            "Transitions": [
                {
                    "Days": 30,
                    "StorageClass": "STANDARD_IA"
                },
                {
                    "Days": 90,
                    "StorageClass": "GLACIER"
                }
            ],
            "Expiration": {
                "Days": 2555
            }
        }
    ]
}
EOF
) --region "$AWS_REGION" 2>/dev/null || warn "Failed to set S3 lifecycle policy"

    else
        warn "Failed to upload backup to S3"
    fi
}

# Function to clean old backups
cleanup_old_backups() {
    log "Cleaning up backups older than $RETENTION_DAYS days..."

    local deleted_count=0

    # Find and delete old local backups
    while IFS= read -r -d '' file; do
        rm "$file"
        ((deleted_count++))
        log "Deleted old backup: $(basename "$file")"
    done < <(find "$BACKUP_DIR" -name "trips_db_backup_*.sql.gz" -mtime +$RETENTION_DAYS -print0)

    # Clean old schema backups
    while IFS= read -r -d '' file; do
        rm "$file"
        ((deleted_count++))
        log "Deleted old schema backup: $(basename "$file")"
    done < <(find "$BACKUP_DIR" -name "trips_db_schema_*.sql" -mtime +$RETENTION_DAYS -print0)

    if [[ $deleted_count -eq 0 ]]; then
        log "No old backups to clean up."
    else
        log "Cleaned up $deleted_count old backup files."
    fi
}

# Function to verify backup
verify_backup() {
    log "Verifying backup integrity..."

    if gzip -t "${BACKUP_PATH}.gz"; then
        log "Backup integrity check passed."
    else
        error "Backup integrity check failed!"
    fi

    # Check if backup contains expected tables
    local table_count=$(gunzip -c "${BACKUP_PATH}.gz" | grep -c "CREATE TABLE" || true)
    if [[ $table_count -gt 0 ]]; then
        log "Backup contains $table_count tables."
    else
        error "Backup appears to be empty or corrupted!"
    fi
}

# Function to create backup metadata
create_metadata() {
    local metadata_file="${BACKUP_PATH}.gz.meta"

    cat > "$metadata_file" <<EOF
{
    "backup_date": "$(date -Iseconds)",
    "database_name": "$DB_NAME",
    "database_host": "$DB_HOST",
    "database_size": "$(get_db_size)",
    "backup_file": "$(basename ${BACKUP_PATH}.gz)",
    "backup_size": "$(du -h ${BACKUP_PATH}.gz | cut -f1)",
    "compression": "gzip",
    "retention_days": $RETENTION_DAYS,
    "schema_version": "$(psql -h $DB_HOST -p $DB_PORT -U $DB_USER -d $DB_NAME -t -c "SELECT version();" | xargs)"
}
EOF

    log "Backup metadata created: $metadata_file"
}

# Function to send notification
send_notification() {
    local status="$1"
    local message="$2"

    # Example: Send to Slack webhook (optional)
    if [[ -n "$SLACK_WEBHOOK_URL" ]]; then
        curl -X POST -H 'Content-type: application/json' \
            --data "{\"text\":\"Database Backup $status: $message\"}" \
            "$SLACK_WEBHOOK_URL" 2>/dev/null || warn "Failed to send Slack notification"
    fi

    # Example: Send email (requires mail command)
    if command -v mail &> /dev/null && [[ -n "$NOTIFICATION_EMAIL" ]]; then
        echo "$message" | mail -s "Database Backup $status" "$NOTIFICATION_EMAIL" || warn "Failed to send email notification"
    fi
}

# Main execution
main() {
    log "Starting database backup process..."
    log "Target database: $DB_HOST:$DB_PORT/$DB_NAME"

    # Check dependencies
    check_dependencies

    # Create backup directory
    create_backup_dir

    # Test database connection
    test_connection

    # Create backups
    create_backup
    create_schema_backup

    # Verify backup
    verify_backup

    # Create metadata
    create_metadata

    # Upload to S3 if configured
    upload_to_s3

    # Clean old backups
    cleanup_old_backups

    # Send success notification
    send_notification "SUCCESS" "Database backup completed successfully: $(basename ${BACKUP_PATH}.gz)"

    log "Backup process completed successfully!"
}

# Handle script arguments
case "${1:-}" in
    --help|-h)
        echo "Usage: $0 [options]"
        echo ""
        echo "Environment Variables:"
        echo "  DB_HOST              Database host (default: localhost)"
        echo "  DB_PORT              Database port (default: 5432)"
        echo "  DB_NAME              Database name (default: trips_db)"
        echo "  DB_USER              Database user (default: trips_user)"
        echo "  DB_PASSWORD          Database password"
        echo "  BACKUP_DIR           Backup directory (default: ./backups)"
        echo "  S3_BUCKET            S3 bucket for upload (optional)"
        echo "  AWS_REGION           AWS region (default: us-east-1)"
        echo "  RETENTION_DAYS       Backup retention days (default: 30)"
        echo "  SLACK_WEBHOOK_URL    Slack webhook for notifications (optional)"
        echo "  NOTIFICATION_EMAIL   Email for notifications (optional)"
        echo ""
        echo "Examples:"
        echo "  $0                          # Basic backup"
        echo "  DB_PASSWORD=secret $0       # With password"
        echo "  S3_BUCKET=my-backups $0     # With S3 upload"
        exit 0
        ;;
    --test)
        check_dependencies
        test_connection
        log "Test completed successfully!"
        exit 0
        ;;
    *)
        main
        ;;
esac