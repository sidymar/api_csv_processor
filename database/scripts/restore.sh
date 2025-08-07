#!/bin/bash
# database/scripts/restore.sh - Database Restore Script

set -e  # Exit on any error

# Configuration
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
DB_NAME="${DB_NAME:-trips_db}"
DB_USER="${DB_USER:-trips_user}"
DB_PASSWORD="${DB_PASSWORD:-trips_password}"

# Restore configuration
BACKUP_FILE="${1:-}"
S3_BUCKET="${S3_BUCKET:-}"
AWS_REGION="${AWS_REGION:-us-east-1}"

# Safety configuration
FORCE_RESTORE="${FORCE_RESTORE:-false}"
CREATE_DB="${CREATE_DB:-true}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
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

info() {
    echo -e "${BLUE}[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $1${NC}"
}

# Function to show usage
show_usage() {
    cat << EOF
Usage: $0 <backup_file> [options]

Arguments:
  backup_file              Path to backup file (.sql or .sql.gz)
                          Or S3 URL (s3://bucket/path/file.sql.gz)

Environment Variables:
  DB_HOST                 Database host (default: localhost)
  DB_PORT                 Database port (default: 5432)
  DB_NAME                 Database name (default: trips_db)
  DB_USER                 Database user (default: trips_user)
  DB_PASSWORD             Database password
  S3_BUCKET              S3 bucket for download (optional)
  AWS_REGION             AWS region (default: us-east-1)
  FORCE_RESTORE          Skip confirmation prompts (default: false)
  CREATE_DB              Create database if not exists (default: true)

Examples:
  $0 backup.sql.gz                    # Restore from local file
  $0 s3://bucket/backup.sql.gz        # Restore from S3
  $0 --list-backups                   # List available backups
  $0 --help                           # Show this help

Safety Features:
  - Prompts for confirmation before destructive operations
  - Creates backup of current database before restore
  - Validates backup file integrity
  - Supports rollback to previous state
EOF
}

# Function to check dependencies
check_dependencies() {
    log "Checking dependencies..."

    if ! command -v psql &> /dev/null; then
        error "psql is not installed. Please install postgresql-client."
    fi

    if ! command -v pg_dump &> /dev/null; then
        error "pg_dump is not installed. Please install postgresql-client."
    fi

    if [[ "$BACKUP_FILE" =~ ^s3:// ]] && ! command -v aws &> /dev/null; then
        error "AWS CLI is not installed but S3 URL provided."
    fi

    log "Dependencies check passed."
}

# Function to test database connection
test_connection() {
    log "Testing database connection..."

    export PGPASSWORD="$DB_PASSWORD"

    if ! pg_isready -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" &> /dev/null; then
        error "Cannot connect to database server at $DB_HOST:$DB_PORT"
    fi

    log "Database connection successful."
}

# Function to check if database exists
database_exists() {
    export PGPASSWORD="$DB_PASSWORD"

    local db_count=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d postgres -t -c "
        SELECT COUNT(*) FROM pg_database WHERE datname = '$DB_NAME';
    " | xargs)

    [[ "$db_count" -eq "1" ]]
}

# Function to create database if needed
create_database() {
    if ! database_exists; then
        if [[ "$CREATE_DB" == "true" ]]; then
            log "Creating database: $DB_NAME"
            export PGPASSWORD="$DB_PASSWORD"
            createdb -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" "$DB_NAME"
        else
            error "Database $DB_NAME does not exist and CREATE_DB is false"
        fi
    else
        log "Database $DB_NAME already exists."
    fi
}

# Function to get current database info
get_current_db_info() {
    if database_exists; then
        export PGPASSWORD="$DB_PASSWORD"

        local table_count=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c "
            SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = 'public';
        " | xargs)

        local trip_count=$(psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -t -c "
            SELECT COUNT(*) FROM trips;
        " 2>/dev/null | xargs || echo "0")

        echo "Tables: $table_count, Trips: $trip_count"
    else
        echo "Database does not exist"
    fi
}

# Function to create safety backup
create_safety_backup() {
    if database_exists; then
        log "Creating safety backup of current database..."

        local safety_backup="./safety_backup_$(date +%Y%m%d_%H%M%S).sql.gz"
        export PGPASSWORD="$DB_PASSWORD"

        if pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" \
            --verbose --no-owner --no-privileges | gzip > "$safety_backup"; then
            log "Safety backup created: $safety_backup"
            echo "$safety_backup" > .last_safety_backup
        else
            warn "Failed to create safety backup"
        fi
    fi
}

# Function to download from S3
download_from_s3() {
    local s3_url="$1"
    local local_file="./$(basename "$s3_url")"

    log "Downloading backup from S3: $s3_url"

    if aws s3 cp "$s3_url" "$local_file" --region "$AWS_REGION"; then
        log "Downloaded to: $local_file"
        echo "$local_file"
    else
        error "Failed to download from S3"
    fi
}

# Function to validate backup file
validate_backup() {
    local file="$1"

    log "Validating backup file: $file"

    if [[ ! -f "$file" ]]; then
        error "Backup file not found: $file"
    fi

    # Check if file is compressed
    if [[ "$file" =~ \.gz$ ]]; then
        if ! gzip -t "$file"; then
            error "Backup file is corrupted (gzip test failed)"
        fi

        # Check content
        local table_count=$(gunzip -c "$file" | grep -c "CREATE TABLE" || true)
        if [[ $table_count -eq 0 ]]; then
            error "Backup file appears to be empty or invalid"
        fi

        log "Backup validation passed. Found $table_count tables."
    else
        # Uncompressed SQL file
        if ! head -n 10 "$file" | grep -q "PostgreSQL"; then
            warn "Backup file may not be a valid PostgreSQL dump"
        fi
    fi
}

# Function to get backup metadata
get_backup_metadata() {
    local file="$1"
    local meta_file="${file}.meta"

    if [[ -f "$meta_file" ]]; then
        log "Backup metadata found:"
        cat "$meta_file" | jq . 2>/dev/null || cat "$meta_file"
    fi
}

# Function to perform restore
perform_restore() {
    local file="$1"

    log "Starting database restore from: $file"
    log "Target database: $DB_HOST:$DB_PORT/$DB_NAME"

    export PGPASSWORD="$DB_PASSWORD"

    # Restore based on file type
    if [[ "$file" =~ \.gz$ ]]; then
        log "Restoring from compressed backup..."
        if gunzip -c "$file" | psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -v ON_ERROR_STOP=1; then
            log "Restore completed successfully!"
        else
            error "