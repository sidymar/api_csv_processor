#!/bin/bash

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

log() {
    echo -e "${GREEN}[$(date +'%H:%M:%S')] $1${NC}"
}

warn() {
    echo -e "${YELLOW}[$(date +'%H:%M:%S')] WARNING: $1${NC}"
}

error() {
    echo -e "${RED}[$(date +'%H:%M:%S')] ERROR: $1${NC}"
    exit 1
}

info() {
    echo -e "${BLUE}[$(date +'%H:%M:%S')] INFO: $1${NC}"
}

# Configuration
PROJECT_NAME="trips-data-pipeline"
PYTHON_VERSION="3.11"
NODE_VERSION="18"

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to check Python version
check_python_version() {
    if command_exists python3; then
        local version=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
        local required="3.11"

        if [ "$(printf '%s\n' "$required" "$version" | sort -V | head -n1)" = "$required" ]; then
            log "Python version $version is compatible"
            return 0
        else
            warn "Python version $version is below required $required"
            return 1
        fi
    else
        error "Python3 is not installed"
    fi
}

# Function to check Node.js version
check_node_version() {
    if command_exists node; then
        local version=$(node --version | sed 's/v//' | cut -d'.' -f1)
        local required="18"

        if [ "$version" -ge "$required" ]; then
            log "Node.js version $version is compatible"
            return 0
        else
            warn "Node.js version $version is below required $required"
            return 1
        fi
    else
        warn "Node.js is not installed (optional)"
        return 1
    fi
}

# Function to check system dependencies
check_system_deps() {
    log "Checking system dependencies..."

    local missing_deps=()

    # Essential tools
    if ! command_exists git; then
        missing_deps+=("git")
    fi

    if ! command_exists curl; then
        missing_deps+=("curl")
    fi

    if ! command_exists docker; then
        missing_deps+=("docker")
    fi

    if ! command_exists docker-compose; then
        missing_deps+=("docker-compose")
    fi

    # PostgreSQL client (optional but recommended)
    if ! command_exists psql; then
        warn "PostgreSQL client (psql) not found - database operations will be limited"
    fi

    # Python development
    if ! check_python_version; then
        missing_deps+=("python3.11+")
    fi

    if ! command_exists pip3; then
        missing_deps+=("pip3")
    fi

    # Optional tools
    check_node_version || true

    if [ ${#missing_deps[@]} -ne 0 ]; then
        error "Missing dependencies: ${missing_deps[*]}"
    fi

    log "System dependencies check passed"
}

# Function to setup Python virtual environment
setup_python_env() {
    log "Setting up Python virtual environment..."

    if [ ! -d "venv" ]; then
        python3 -m venv venv
        log "Virtual environment created"
    else
        log "Virtual environment already exists"
    fi

    # Activate virtual environment
    source venv/bin/activate

    # Upgrade pip
    pip install --upgrade pip

    # Install dependencies
    if [ -f "api/requirements.txt" ]; then
        log "Installing Python dependencies..."
        pip install -r api/requirements.txt
        log "Python dependencies installed"
    else
        warn "api/requirements.txt not found"
    fi

    # Install development dependencies
    log "Installing development dependencies..."
    pip install pytest pytest-asyncio pytest-cov black flake8 mypy
}

# Function to create necessary directories
create_directories() {
    log "Creating project directories..."

    local dirs=(
        "uploads"
        "logs"
        "backups"
        "data"
        ".pytest_cache"
        "htmlcov"
    )

    for dir in "${dirs[@]}"; do
        if [ ! -d "$dir" ]; then
            mkdir -p "$dir"
            log "Created directory: $dir"
        fi
    done
}

# Function to setup environment file
setup_env_file() {
    if [ ! -f ".env" ]; then
        log "Creating .env file from template..."

        cat > .env << EOF
# Database Configuration
DATABASE_URL=postgresql://trips_user:trips_password@localhost:5432/trips_db

# Redis Configuration
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_PASSWORD=

# Application Configuration
APP_HOST=0.0.0.0
APP_PORT=8000
DEBUG=true

# Performance Configuration
DEFAULT_CHUNK_SIZE=10000
MAX_WORKERS=4

# File Upload Configuration
MAX_FILE_SIZE=104857600

# CORS Configuration
CORS_ORIGINS=*

# AWS Configuration (for production)
AWS_REGION=us-east-1
S3_BUCKET_UPLOADS=
S3_BUCKET_BACKUPS=

# Monitoring (optional)
SLACK_WEBHOOK_URL=
NOTIFICATION_EMAIL=
EOF

        log ".env file created"
    else
        log ".env file already exists"
    fi
}

# Function to setup pre-commit hooks
setup_pre_commit_hooks() {
    log "Setting up pre-commit hooks..."

    if command_exists pre-commit; then
        if [ ! -f ".pre-commit-config.yaml" ]; then
            cat > .pre-commit-config.yaml << EOF
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.4.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-added-large-files
      - id: check-merge-conflict

  - repo: https://github.com/psf/black
    rev: 23.3.0
    hooks:
      - id: black
        files: ^api/

  - repo: https://github.com/pycqa/flake8
    rev: 6.0.0
    hooks:
      - id: flake8
        files: ^