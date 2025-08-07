#!/bin/bash

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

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
TEST_TYPES="${TEST_TYPES:-unit integration}"
COVERAGE_THRESHOLD="${COVERAGE_THRESHOLD:-80}"
PARALLEL_TESTS="${PARALLEL_TESTS:-true}"
VERBOSE="${VERBOSE:-false}"

# Function to check test dependencies
check_test_deps() {
    log "Checking test dependencies..."

    if [ ! -d "venv" ]; then
        warn "Virtual environment not found, creating one..."
        python3 -m venv venv
    fi

    source venv/bin/activate

    # Install test dependencies
    pip install -q pytest pytest-asyncio pytest-cov pytest-xdist httpx

    log "Test dependencies ready"
}

# Function to setup test environment
setup_test_env() {
    log "Setting up test environment..."

    # Create test environment file
    cat > .env.test << EOF
DATABASE_URL=sqlite:///./test_trips.db
REDIS_HOST=localhost
REDIS_PORT=6379
DEBUG=true
TESTING=true
EOF

    # Ensure test directories exist
    mkdir -p api/tests/reports
    mkdir -p logs/tests

    log "Test environment ready"
}

# Function to run unit tests
run_unit_tests() {
    log "Running unit tests..."

    cd api

    local pytest_args=()

    if [ "$VERBOSE" = "true" ]; then
        pytest_args+=("-v")
    fi

    if [ "$PARALLEL_TESTS" = "true" ]; then
        pytest_args+=("-n" "auto")
    fi

    # Run unit tests with coverage
    python -m pytest \
        tests/ \
        "${pytest_args[@]}" \
        --cov=. \
        --cov-report=html:htmlcov \
        --cov-report=xml:coverage.xml \
        --cov-report=term \
        --cov-fail-under="$COVERAGE_THRESHOLD" \
        --junit-xml=tests/reports/unit-tests.xml \
        || { cd ..; error "Unit tests failed"; }

    cd ..
    log "Unit tests completed"
}

# Function to run integration tests
run_integration_tests() {
    log "Running integration tests..."

    # Start test database
    docker-compose -f docker-compose.test.yml up -d postgres redis

    # Wait for services
    sleep 5

    cd api

    # Run integration tests
    python -m pytest \
        tests/ \
        -m "integration" \
        -v \
        --junit-xml=tests/reports/integration-tests.xml \
        || { cd ..; docker-compose -f docker-compose.test.yml down; error "Integration tests failed"; }

    cd ..

    # Cleanup
    docker-compose -f docker-compose.test.yml down

    log "Integration tests completed"
}

# Function to run API tests
run_api_tests() {
    log "Running API tests..."

    # Start full stack for API testing
    docker-compose up -d

    # Wait for API to be ready
    log "Waiting for API to be ready..."
    for i in {1..30}; do
        if curl -s http://localhost:8000/health >/dev/null 2>&1; then
            break
        fi
        sleep 2
        if [ $i -eq 30 ]; then
            error "API failed to start"
        fi
    done

    cd api

    # Run API tests
    python -m pytest \
        tests/ \
        -m "api" \
        -v \
        --junit-xml=tests/reports/api-tests.xml \
        || { cd ..; docker-compose down; error "API tests failed"; }

    cd ..

    log "API tests completed"
}

# Function to run load tests
run_load_tests() {
    log "Running load tests..."

    if [ ! -f "scripts/load_test.py" ]; then
        warn "Load test script not found, skipping load tests"
        return 0
    fi

    # Ensure API is running
    if ! curl -s http://localhost:8000/health >/dev/null 2>&1; then
        log "Starting API for load tests..."
        docker-compose up -d
        sleep 10
    fi

    # Run load tests
    python scripts/load_test.py \
        --url http://localhost:8000 \
        --concurrent 10 \
        --requests 100 \
        --report-file logs/tests/load-test-report.json \
        || warn "Load tests failed"

    log "Load tests completed"
}

# Function to run linting
run_linting() {
    log "Running code linting..."

    source venv/bin/activate

    cd api

    # Install linting tools
    pip install -q flake8 black mypy

    # Run black (code formatting)
    black --check . || {
        warn "Code formatting issues found. Run 'black .' to fix them."
        return 1
    }

    # Run flake8 (style guide)
    flake8 . --max-line-length=88 --extend-ignore=E203 || {
        warn "Style guide violations found"
        return 1
    }

    # Run mypy (type checking)
    mypy . --ignore-missing-imports || {
        warn "Type checking issues found"
        return 1
    }

    cd ..
    log "Linting completed"
}

# Function to run security tests
run_security_tests() {
    log "Running security tests..."

    source venv/bin/activate

    # Install security tools
    pip install -q bandit safety

    cd api

    # Run bandit (security linting)
    bandit -r . -f json -o tests/reports/security-report.json || {
        warn "Security issues found in code"
        return 1
    }

    # Check for known vulnerabilities
    safety check --json --output tests/reports/safety-report.json || {
        warn "Known vulnerabilities found in dependencies"
        return 1
    }

    cd ..
    log "Security tests completed"
}

# Function to generate test report
generate_test_report() {
    log "Generating test report..."

    local report_file="logs/tests/test-report-$(date +%Y%m%d-%H%M%S).html"

    cat > "$report_file" << EOF
<!DOCTYPE html>
<html>
<head>
    <title>Test Report - $(date)</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; }
        .header { background: #f0f0f0; padding: 20px; border-radius: 5px; }
        .section { margin: 20px 0; padding: 15px; border: 1px solid #ddd; border-radius: 5px; }
        .pass { color: green; }
        .fail { color: red; }
        .warn { color: orange; }
        .coverage { background: #e8f5e8; }
        pre { background: #f5f5f5; padding: 10px; overflow-x: auto; }
    </style>
</head>
<body>
    <div class="header">
        <h1>Test Report</h1>
        <p>Generated: $(date)</p>
        <p>Project: Vehicle Trips Data Engineering Pipeline</p>
    </div>
EOF

    # Add coverage information if available
    if [ -f "api/coverage.xml" ]; then
        local coverage=$(grep -o 'line-rate="[^"]*"' api/coverage.xml | head -1 | cut -d'"' -f2)
        coverage=$(echo "$coverage * 100" | bc -l | cut -d'.' -f1)

        cat >> "$report_file" << EOF
    <div class="section coverage">
        <h2>Code Coverage</h2>
        <p>Overall Coverage: <strong>${coverage}%</strong></p>
        <p>Coverage Report: <a href="../api/htmlcov/index.html">View HTML Report</a></p>
    </div>
EOF
    fi

    # Add test results
    cat >> "$report_file" << EOF
    <div class="section">
        <h2>Test Results</h2>
        <p>Detailed test results are available in the following files:</p>
        <ul>
            <li><a href="../api/tests/reports/unit-tests.xml">Unit Tests (JUnit XML)</a></li>
            <li><a href="../api/tests/reports/integration-tests.xml">Integration Tests (JUnit XML)</a></li>
            <li><a href="../api/tests/reports/api-tests.xml">API Tests (JUnit XML)</a></li>
        </ul>
    </div>

    <div class="section">
        <h2>Security Analysis</h2>
        <ul>
            <li><a href="../api/tests/reports/security-report.json">Security Report (JSON)</a></li>
            <li><a href="../api/tests/reports/safety-report.json">Dependency Safety Report (JSON)</a></li>
        </ul>
    </div>

    <div class="section">
        <h2>Load Testing</h2>
        <ul>
            <li><a href="../logs/tests/load-test-report.json">Load Test Report (JSON)</a></li>
        </ul>
    </div>
</body>
</html>
EOF

    log "Test report generated: $report_file"
}

# Function to cleanup test artifacts
cleanup() {
    log "Cleaning up test artifacts..."

    # Remove test databases
    rm -f api/test_trips.db*

    # Remove test environment
    rm -f .env.test

    # Stop test containers
    docker-compose -f docker-compose.test.yml down >/dev/null 2>&1 || true

    log "Cleanup completed"
}

# Function to show test summary
show_summary() {
    echo
    log "🎯 Test Summary"
    echo

    if [ -f "api/coverage.xml" ]; then
        local coverage=$(grep -o 'line-rate="[^"]*"' api/coverage.xml | head -1 | cut -d'"' -f2)
        coverage=$(echo "$coverage * 100" | bc -l | cut -d'.' -f1)
        info "Code Coverage: ${coverage}%"
    fi

    info "Reports available in:"
    echo "  - Coverage: api/htmlcov/index.html"
    echo "  - Test Results: api/tests/reports/"
    echo "  - Logs: logs/tests/"
    echo

    if [ -f "logs/tests/test-report-"*.html ]; then
        local latest_report=$(ls -t logs/tests/test-report-*.html | head -1)
        info "Latest test report: $latest_report"
    fi
}

# Main test function
main() {
    log "🧪 Starting test suite..."

    # Setup
    setup_test_env
    check_test_deps

    # Activate virtual environment
    source venv/bin/activate

    # Run tests based on configuration
    local failed_tests=()

    if [[ "$TEST_TYPES" == *"unit"* ]]; then
        run_unit_tests || failed_tests+=("unit")
    fi

    if [[ "$TEST_TYPES" == *"integration"* ]]; then
        run_integration_tests || failed_tests+=("integration")
    fi

    if [[ "$TEST_TYPES" == *"api"* ]]; then
        run_api_tests || failed_tests+=("api")
    fi

    if [[ "$TEST_TYPES" == *"load"* ]]; then
        run_load_tests || failed_tests+=("load")
    fi

    if [[ "$TEST_TYPES" == *"lint"* ]]; then
        run_linting || failed_tests+=("linting")
    fi

    if [[ "$TEST_TYPES" == *"security"* ]]; then
        run_security_tests || failed_tests+=("security")
    fi

    # Generate report
    generate_test_report

    # Cleanup
    cleanup

    # Show summary
    show_summary

    # Exit with appropriate code
    if [ ${#failed_tests[@]} -eq 0 ]; then
        log "✅ All tests passed!"
        exit 0
    else
        error "❌ Some tests failed: ${failed_tests[*]}"
        exit 1
    fi
}

# Handle command line arguments
case "${1:-}" in
    --help|-h)
        cat << EOF
Usage: $0 [options]

Options:
  --help, -h          Show this help message
  --unit              Run only unit tests
  --integration       Run only integration tests
  --api               Run only API tests
  --load              Run only load tests
  --lint              Run only linting
  --security          Run only security tests
  --all               Run all test types
  --coverage          Run tests with coverage report
  --parallel          Run tests in parallel
  --verbose           Verbose output

Environment Variables:
  TEST_TYPES          Space-separated test types (default: "unit integration")
  COVERAGE_THRESHOLD  Minimum coverage percentage (default: 80)
  PARALLEL_TESTS      Run tests in parallel (default: true)
  VERBOSE             Verbose output (default: false)

Examples:
  $0                      # Run unit and integration tests
  $0 --all               # Run all test types
  $0 --unit --coverage   # Run unit tests with coverage
  TEST_TYPES="unit api" $0  # Run specific test types
EOF
        exit 0
        ;;
    --unit)
        export TEST_TYPES="unit"
        main
        ;;
    --integration)
        export TEST_TYPES="integration"
        main
        ;;
    --api)
        export TEST_TYPES="api"
        main
        ;;
    --load)
        export TEST_TYPES="load"
        main
        ;;
    --lint)
        export TEST_TYPES="lint"
        main
        ;;
    --security)
        export TEST_TYPES="security"
        main
        ;;
    --all)
        export TEST_TYPES="unit integration api load lint security"
        main
        ;;
    --coverage)
        export TEST_TYPES="unit integration"
        export VERBOSE="true"
        main
        ;;
    --parallel)
        export PARALLEL_TESTS="true"
        main
        ;;
    --verbose)
        export VERBOSE="true"
        main
        ;;
    *)
        main
        ;;
esac