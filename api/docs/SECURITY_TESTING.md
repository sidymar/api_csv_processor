# 🔒 Security Testing Guide

This guide walks you through testing all the security features implemented in the trips data pipeline.

## 🚀 **Quick Start Testing**

### Step 1: Start the Services

#### Quick Setup (Automated)
```bash
# Run the automated setup script
cd tirps-data-pipeline/api/scripts
./setup_testing.sh
```

#### Manual Setup
```bash
# Start with security environment variables
cd tirps-data-pipeline

# Set up secure environment
export API_KEY="test-api-key-32-characters-long-secure"
export JWT_SECRET_KEY="test-jwt-secret-key-64-characters-long-very-secure-for-testing-only"
export CORS_ORIGINS="http://localhost:3000"

# Start services
docker-compose up -d

# Wait for services to be ready
docker-compose logs -f api
```

### Step 2: Verify Health Check (No Auth Required)
```bash
curl -v http://localhost:8000/health
# Expected: 200 OK
```

---

## 🧪 **SECURITY TEST SUITE**

### **Test 1: Authentication Protection** 🔐

#### Test 1a: Endpoints Require Authentication
```bash
# Test protected analytics endpoint without auth
curl -v http://localhost:8000/analytics/regions

# Expected Response:
# HTTP/1.1 403 Forbidden
# {"detail":"Not authenticated"}
```

#### Test 1b: Invalid API Key Rejection
```bash
# Test with invalid API key
curl -v -H "Authorization: Bearer invalid-key" \
  http://localhost:8000/analytics/regions

# Expected Response:
# HTTP/1.1 401 Unauthorized
# {"detail":"Invalid API key"}
```

#### Test 1c: Valid API Key Acceptance
```bash
# Test with valid API key
curl -v -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  http://localhost:8000/analytics/regions

# Expected Response:
# HTTP/1.1 200 OK
# {"regions": [...]}
```

### **Test 2: File Upload Security** 📁

#### Test 2a: File Type Validation
```bash
# Create a test executable file
echo "malicious content" > test_malicious.exe

# Try to upload non-CSV file
curl -v -X POST "http://localhost:8000/ingest/" \
  -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  -F "file=@test_malicious.exe"

# Expected Response:
# HTTP/1.1 400 Bad Request
# {"detail":"Only CSV files are allowed"}
```

#### Test 2b: Malicious Content Detection
```bash
# Create a CSV with malicious content
echo '<script>alert("xss")</script>,origin,destination' > malicious.csv

# Try to upload malicious CSV
curl -v -X POST "http://localhost:8000/ingest/" \
  -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  -F "file=@malicious.csv"

# Expected Response:
# HTTP/1.1 400 Bad Request
# {"detail":"File contains potentially malicious content"}
```

#### Test 2c: Valid CSV Upload
```bash
# Create a valid test CSV
cat > valid_trips.csv << 'EOF'
region,origin_coord,destination_coord,datetime,datasource
Prague,POINT (14.4378 50.0755),POINT (14.4656 50.0596),2018-05-28 09:03:40,funny_car
Turin,POINT (7.6869 45.0578),POINT (7.6815 45.0607),2018-05-21 02:54:04,baba_car
EOF

# Upload valid CSV
curl -v -X POST "http://localhost:8000/ingest/" \
  -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  -F "file=@valid_trips.csv"

# Expected Response:
# HTTP/1.1 200 OK
# {"job_id":"...", "status":"started", ...}
```

### **Test 3: Rate Limiting** ⏱️

#### Test 3a: General Rate Limiting
```bash
# Test general rate limiting (60 requests/minute)
for i in {1..65}; do
  echo "Request $i"
  curl -s -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
    http://localhost:8000/analytics/regions | head -1
  sleep 0.5
done

# Expected: After ~60 requests, should see:
# HTTP/1.1 429 Too Many Requests
# {"detail":"Rate limit exceeded. Please try again later."}
```

#### Test 3b: Upload Rate Limiting
```bash
# Test upload rate limiting (10 uploads/hour)
for i in {1..12}; do
  echo "Upload $i"
  curl -s -X POST "http://localhost:8000/ingest/" \
    -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
    -F "file=@valid_trips.csv" | grep -o '"status":"[^"]*"'
  sleep 2
done

# Expected: After ~10 uploads, should see:
# HTTP/1.1 429 Too Many Requests
# {"detail":"Upload rate limit exceeded. Please try again later."}
```

### **Test 4: Input Validation** ✅

#### Test 4a: Coordinate Validation
```bash
# Test invalid coordinates in bounding box
curl -v -X POST "http://localhost:8000/analytics/weekly-trips" \
  -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  -H "Content-Type: application/json" \
  -d '{
    "bounding_box": {
      "min_lat": -91.0,
      "max_lat": 91.0,
      "min_lon": -181.0,
      "max_lon": 181.0
    }
  }'

# Expected Response:
# HTTP/1.1 422 Unprocessable Entity
# Validation error about invalid coordinates
```

#### Test 4b: Region Name Validation
```bash
# Test region with malicious characters
curl -v -X POST "http://localhost:8000/analytics/weekly-trips" \
  -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  -H "Content-Type: application/json" \
  -d '{
    "region": "<script>alert(\"xss\")</script>"
  }'

# Expected Response:
# HTTP/1.1 422 Unprocessable Entity
# Validation error about invalid characters
```

### **Test 5: CORS Configuration** 🌐

#### Test 5a: CORS Headers
```bash
# Test CORS preflight request
curl -v -X OPTIONS "http://localhost:8000/analytics/regions" \
  -H "Origin: http://localhost:3000" \
  -H "Access-Control-Request-Method: GET" \
  -H "Access-Control-Request-Headers: Authorization"

# Expected: CORS headers should be present and restrictive
# Access-Control-Allow-Origin: http://localhost:3000
# Access-Control-Allow-Methods: GET, POST, PUT, DELETE
```

#### Test 5b: Unauthorized Origin
```bash
# Test from unauthorized origin
curl -v -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  -H "Origin: http://malicious-site.com" \
  http://localhost:8000/analytics/regions

# Expected: Request might succeed but CORS headers should not include malicious origin
```

---

## 🧪 **AUTOMATED SECURITY TESTS**

### Quick Automated Test Suite
```bash
# Run the automated security test script
cd tirps-data-pipeline/api/scripts
./test_security.sh

# This will run all security tests and provide a summary
```

### Detailed Python Test Suite
```bash
# Install test dependencies
pip install pytest pytest-asyncio httpx

# Run security tests
cd tirps-data-pipeline/api
python -m pytest tests/test_security.py -v

# Expected output:
# test_security.py::TestAuthentication::test_endpoint_requires_auth PASSED
# test_security.py::TestFileUploadSecurity::test_validate_csv_file PASSED
# test_security.py::TestInputValidation::test_sanitize_string_input PASSED
# ... (all tests should pass)
```

### Run All Tests
```bash
# Run complete test suite
python -m pytest tests/ -v --cov=api

# Check test coverage
python -m pytest tests/ --cov=api --cov-report=html
# Open htmlcov/index.html to see coverage report
```

---

## 📊 **MONITORING & VERIFICATION**

### Check Security Logs
```bash
# Monitor API logs for security events
docker-compose logs -f api | grep -E "(WARNING|ERROR|Invalid|Unauthorized|Rate limit)"

# Monitor authentication attempts
docker-compose logs api | grep "API key\|authentication"

# Monitor file upload security
docker-compose logs api | grep -E "(malicious|File validation|Upload rate)"
```

### Verify Configuration
```bash
# Check environment variables are loaded correctly
docker-compose exec api python -c "
from api.config import settings
print(f'API_KEY set: {bool(settings.API_KEY)}')
print(f'CORS Origins: {settings.CORS_ORIGINS}')
print(f'Rate limit: {settings.RATE_LIMIT_PER_MINUTE}/min')
print(f'Upload limit: {settings.UPLOAD_RATE_LIMIT_PER_HOUR}/hour')
print(f'File scanning: {settings.SCAN_UPLOADED_FILES}')
"
```

---

## 🔍 **PERFORMANCE TESTING**

### Test Performance Impact
```bash
# Measure response times with security enabled
time curl -s -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  http://localhost:8000/analytics/regions > /dev/null

# Test file upload performance
time curl -s -X POST "http://localhost:8000/ingest/" \
  -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  -F "file=@valid_trips.csv" > /dev/null
```

### Load Testing (Optional)
```bash
# Install wrk for load testing
# brew install wrk (macOS) or apt install wrk (Ubuntu)

# Test API performance under load
wrk -t4 -c100 -d30s --timeout=10s \
  -H "Authorization: Bearer test-api-key-32-characters-long-secure" \
  http://localhost:8000/health

# Expected: Should handle load gracefully with rate limiting
```

---

## ✅ **TEST RESULTS CHECKLIST**

Mark each test as you complete it:

### Authentication & Authorization
- [ ] Endpoints require authentication (403 without auth)
- [ ] Invalid API key rejected (401)
- [ ] Valid API key accepted (200)
- [ ] JWT token creation and verification works

### File Upload Security
- [ ] Non-CSV files rejected (400)
- [ ] Malicious content detected (400)
- [ ] Valid CSV files accepted (200)
- [ ] File size limits enforced
- [ ] Secure filenames generated

### Rate Limiting
- [ ] General rate limiting works (429 after limit)
- [ ] Upload rate limiting works (429 after limit)
- [ ] Different limits for different endpoints
- [ ] Rate limiting per IP address

### Input Validation
- [ ] Invalid coordinates rejected (422)
- [ ] Malicious region names rejected (422)
- [ ] String length limits enforced
- [ ] SQL injection protection works

### CORS Security
- [ ] CORS headers properly configured
- [ ] Only allowed origins accepted
- [ ] Only allowed methods permitted
- [ ] Only allowed headers accepted

### Monitoring & Logging
- [ ] Security events logged properly
- [ ] Configuration values correct
- [ ] Performance impact minimal
- [ ] Error handling works correctly

---

## 🚨 **TROUBLESHOOTING**

### Common Issues

**Authentication not working:**
```bash
# Check API key is set correctly
echo $API_KEY
# Should be 32+ characters

# Check it matches in container
docker-compose exec api printenv API_KEY
```

**File uploads failing:**
```bash
# Check file permissions
ls -la valid_trips.csv

# Check file content type
file --mime-type valid_trips.csv
# Should be: text/plain or text/csv
```

**Rate limiting too strict:**
```bash
# Temporarily increase limits for testing
export RATE_LIMIT_PER_MINUTE=1000
export UPLOAD_RATE_LIMIT_PER_HOUR=100
docker-compose up -d
```

**Tests failing:**
```bash
# Install missing dependencies
pip install python-magic pyjwt cryptography

# Check Python version (should be 3.8+)
python --version
```

---

## 🎉 **SUCCESS CRITERIA**

Your security implementation is successful if:

1. ✅ All authentication tests pass
2. ✅ File upload security blocks malicious content
3. ✅ Rate limiting prevents abuse
4. ✅ Input validation rejects invalid data
5. ✅ CORS is properly configured
6. ✅ Automated tests pass
7. ✅ Performance impact is minimal (<10ms overhead)
8. ✅ Security events are logged properly

**Ready for production deployment!** 🚀