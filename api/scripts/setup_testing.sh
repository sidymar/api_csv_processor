#!/bin/bash

set -e

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo -e "${BLUE}🚀 Setting up Security Testing Environment${NC}"
echo "==========================================="

# Step 1: Set environment variables
echo -e "${BLUE}Step 1: Setting up environment variables${NC}"
export API_KEY="test-api-key-32-characters-long-secure"
export JWT_SECRET_KEY="test-jwt-secret-key-64-characters-long-very-secure-for-testing-only"
export CORS_ORIGINS="http://localhost:3000"
export DEBUG="false"

echo "✅ Environment variables set:"
echo "   API_KEY: ${API_KEY:0:10}..."
echo "   JWT_SECRET_KEY: ${JWT_SECRET_KEY:0:10}..."
echo "   CORS_ORIGINS: $CORS_ORIGINS"

# Step 2: Navigate to project root and stop any existing containers
echo -e "\n${BLUE}Step 2: Stopping existing containers${NC}"
cd ../../  # Go to tirps-data-pipeline root
docker-compose down --remove-orphans || true

# Step 3: Build and start services
echo -e "\n${BLUE}Step 3: Building and starting services${NC}"
docker-compose up -d --build

# Step 4: Wait for services to be ready
echo -e "\n${BLUE}Step 4: Waiting for services to be ready${NC}"
echo "Waiting for PostgreSQL..."
until docker-compose exec -T postgres pg_isready -U trips_user -d trips_db; do
    echo "PostgreSQL is unavailable - sleeping"
    sleep 2
done
echo "✅ PostgreSQL is ready"

echo "Waiting for Redis..."
until docker-compose exec -T redis redis-cli ping | grep -q PONG; do
    echo "Redis is unavailable - sleeping"
    sleep 2
done
echo "✅ Redis is ready"

echo "Waiting for API..."
for i in {1..30}; do
    if curl -s http://localhost:8000/health > /dev/null 2>&1; then
        echo "✅ API is ready"
        break
    fi
    echo "API is unavailable - sleeping ($i/30)"
    sleep 2
done

# Step 5: Check all services are healthy
echo -e "\n${BLUE}Step 5: Health check${NC}"
api_health=$(curl -s http://localhost:8000/health | grep -o '"status":"[^"]*"' || echo "failed")
echo "API Health: $api_health"

# Step 6: Create test data files
echo -e "\n${BLUE}Step 6: Creating test data files${NC}"

# Valid CSV for testing
cat > sample_trips.csv << 'EOF'
region,origin_coord,destination_coord,datetime,datasource
Prague,POINT (14.4378 50.0755),POINT (14.4656 50.0596),2018-05-28 09:03:40,funny_car
Turin,POINT (7.6869 45.0578),POINT (7.6815 45.0607),2018-05-21 02:54:04,baba_car
Prague,POINT (14.4378 50.0755),POINT (14.4656 50.0596),2018-05-28 10:15:30,quick_car
Turin,POINT (7.6869 45.0578),POINT (7.6825 45.0617),2018-05-21 08:30:15,fast_car
Prague,POINT (14.4400 50.0800),POINT (14.4700 50.0600),2018-05-28 14:22:45,cheap_mobile
EOF

echo "✅ Test data files created:"
echo "   sample_trips.csv (5 test trips)"

# Step 7: Install Python dependencies for testing
echo -e "\n${BLUE}Step 7: Installing test dependencies${NC}"
if command -v pip &> /dev/null; then
    pip install pytest pytest-asyncio httpx python-magic pyjwt cryptography > /dev/null 2>&1 || true
    echo "✅ Python test dependencies installed"
else
    echo "⚠️  pip not found - you may need to install test dependencies manually"
fi

# Summary
echo -e "\n${GREEN}🎉 Setup Complete!${NC}"
echo "=================="
echo "Services running:"
echo "  • API: http://localhost:8000"
echo "  • PostgreSQL: localhost:5432"
echo "  • Redis: localhost:6379"
echo ""
echo "Environment:"
echo "  • API_KEY: $API_KEY"
echo "  • JWT_SECRET_KEY: [SET]"
echo "  • CORS_ORIGINS: $CORS_ORIGINS"
echo ""
echo "Test files created:"
echo "  • sample_trips.csv"
echo ""
echo -e "${YELLOW}Next steps:${NC}"
echo "1. Run security tests: ./api/scripts/test_security.sh"
echo "2. Or run manual tests following api/docs/SECURITY_TESTING.md"
echo "3. Or run automated tests: cd api && python -m pytest tests/test_security.py -v"
echo ""
echo -e "${YELLOW}To stop services:${NC} docker-compose down"