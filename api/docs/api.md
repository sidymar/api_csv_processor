# API Documentation

## Overview

The Vehicle Trips Data Engineering Pipeline provides a RESTful API for ingesting, processing, and analyzing vehicle trip data. The API is built with FastAPI and provides real-time monitoring capabilities without polling.

## Base URL

- **Development**: `http://localhost:8000`
- **Staging**: `https://staging-api.trips-pipeline.com`
- **Production**: `https://api.trips-pipeline.com`

## Authentication

Currently, the API does not require authentication for development. In production, consider implementing:
- API key authentication
- JWT tokens
- OAuth 2.0

## Rate Limiting

- **General endpoints**: 10 requests/second
- **Upload endpoints**: 2 requests/second
- **Health checks**: No limit

## Data Format

### CSV File Requirements

Upload files must be CSV format with the following columns:

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `region` | string | Geographic region name | `"Prague"` |
| `origin_coord` | string | Origin coordinates | `"POINT (50.0755 14.4378)"` |
| `destination_coord` | string | Destination coordinates | `"POINT (50.0596 14.4656)"` |
| `datetime` | string | Trip timestamp (ISO format) | `"2024-01-15T10:30:00"` |
| `datasource` | string | Data source identifier | `"mobile_app"` |

### Coordinate Formats

The API accepts multiple coordinate formats:
- `POINT (latitude longitude)` - PostGIS format
- `latitude,longitude` - Comma-separated
- `latitude longitude` - Space-separated

## Endpoints

### Health Checks

#### GET /health
Basic health check endpoint.

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-15T10:30:00.000Z",
  "service": "trips-data-pipeline"
}
```

#### GET /health/detailed
Detailed health check including dependencies.

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-15T10:30:00.000Z",
  "service": "trips-data-pipeline",
  "checks": {
    "database": {
      "status": "healthy",
      "message": "Database connection successful"
    },
    "redis": {
      "status": "healthy",
      "message": "Redis connection successful"
    },
    "database_tables": {
      "status": "healthy",
      "message": "Found 6 required tables"
    }
  }
}
```

#### GET /health/metrics
System metrics for monitoring.

**Response:**
```json
{
  "timestamp": "2024-01-15T10:30:00.000Z",
  "metrics": {
    "total_trips": 1500000,
    "total_jobs": 45,
    "active_jobs": 2,
    "latest_trip_date": "2024-01-15T09:45:00.000Z"
  }
}
```

### Data Ingestion

#### POST /ingest
Upload and process CSV file containing trip data.

**Parameters:**
- `file` (form-data): CSV file to upload
- `chunk_size` (optional): Processing chunk size (default: 10000)

**Request:**
```bash
curl -X POST "http://localhost:8000/ingest" \
  -F "file=@trips_data.csv" \
  -F "chunk_size=5000"
```

**Response:**
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "started",
  "created_at": "2024-01-15T10:30:00.000Z",
  "message": "Ingestion job 550e8400-e29b-41d4-a716-446655440000 started for file trips_data.csv"
}
```

#### GET /ingest/{job_id}/status
Get current status of an ingestion job.

**Response:**
```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "processing",
  "progress_percent": 65.5,
  "total_rows": 10000,
  "processed_rows": 6550,
  "successful_rows": 6500,
  "failed_rows": 50,
  "message": "Processed 6550/10000 rows (65.5%)",
  "timestamp": "2024-01-15T10:35:00.000Z"
}
```

**Status Values:**
- `started` - Job has been queued
- `processing` - Job is currently processing
- `completed` - Job completed successfully
- `failed` - Job failed with errors
- `cancelled` - Job was cancelled by user

#### GET /ingest/{job_id}/stream
Stream real-time job updates via Server-Sent Events.

**Response:** (Server-Sent Events)
```
data: {"job_id":"550e8400-e29b-41d4-a716-446655440000","status":"processing","progress_percent":25.0,"message":"Processed 2500/10000 rows"}

data: {"job_id":"550e8400-e29b-41d4-a716-446655440000","status":"processing","progress_percent":50.0,"message":"Processed 5000/10000 rows"}

data: {"job_id":"550e8400-e29b-41d4-a716-446655440000","status":"completed","progress_percent":100.0,"message":"Successfully processed 9950 trips. Failed: 50"}
```

#### GET /ingest/jobs
List ingestion jobs with optional filtering.

**Parameters:**
- `limit` (optional): Number of jobs to return (default: 50)
- `offset` (optional): Pagination offset (default: 0)
- `status` (optional): Filter by status

**Response:**
```json
{
  "jobs": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440000",
      "filename": "trips_data.csv",
      "status": "completed",
      "progress_percent": 100.0,
      "total_rows": 10000,
      "successful_rows": 9950,
      "failed_rows": 50,
      "created_at": "2024-01-15T10:30:00.000Z",
      "completed_at": "2024-01-15T10:35:00.000Z"
    }
  ],
  "limit": 50,
  "offset": 0,
  "total": 45
}
```

#### DELETE /ingest/{job_id}
Cancel a running ingestion job.

**Response:**
```json
{
  "message": "Job 550e8400-e29b-41d4-a716-446655440000 cancelled successfully"
}
```

### Analytics

#### POST /analytics/weekly-trips
Get weekly average number of trips for a specific area.

**Request Body:**
```json
{
  "region": "Prague"
}
```

OR

```json
{
  "bounding_box": {
    "min_lat": 49.9,
    "max_lat": 50.2,
    "min_lon": 14.0,
    "max_lon": 14.8
  }
}
```

**Response:**
```json
{
  "area_type": "region",
  "area_identifier": "Prague",
  "weekly_average": 1250.5,
  "total_trips": 15006,
  "weeks_analyzed": 12
}
```

#### GET /analytics/trip-groups
Get grouped trips with similar origin, destination, and time of day.

**Parameters:**
- `limit` (optional): Number of groups to return (default: 100)
- `offset` (optional): Pagination offset (default: 0)
- `min_trip_count` (optional): Minimum trips in group (default: 1)
- `region` (optional): Filter by region

**Response:**
```json
{
  "groups": [
    {
      "id": 1,
      "region": "Prague",
      "origin_area": {
        "lat": 50.075,
        "lon": 14.438
      },
      "destination_area": {
        "lat": 50.060,
        "lon": 14.466
      },
      "time_period": "Morning (6-11)",
      "trip_count": 125,
      "first_seen": "2024-01-01T08:30:00.000Z",
      "last_updated": "2024-01-15T10:00:00.000Z"
    }
  ],
  "limit": 100,
  "offset": 0,
  "min_trip_count": 1,
  "region_filter": null
}
```

#### GET /analytics/regions
Get all available regions with statistics.

**Response:**
```json
{
  "regions": [
    {
      "name": "Prague",
      "total_trips": 15006,
      "first_trip_date": "2024-01-01T00:00:00.000Z",
      "last_trip_date": "2024-01-15T23:59:59.000Z",
      "bounding_box": {
        "min_lat": 49.9,
        "max_lat": 50.2,
        "min_lon": 14.0,
        "max_lon": 14.8
      }
    }
  ]
}
```

#### GET /analytics/datasources
Get all datasources grouped by region.

**Response:**
```json
{
  "datasources": {
    "Prague": [
      {
        "name": "cheap_mobile",
        "total_trips": 5000,
        "first_appearance": "2024-01-01T00:00:00.000Z",
        "last_appearance": "2024-01-15T23:59:59.000Z"
      }
    ]
  }
}
```

#### GET /analytics/region-comparison
Compare the two most commonly appearing regions (Bonus Question 1).

**Response:**
```json
{
  "top_regions": [
    {
      "name": "Prague",
      "total_trips": 15006
    },
    {
      "name": "Turin",
      "total_trips": 12500
    }
  ],
  "latest_datasources": [
    {
      "region": "Prague",
      "datasource": "premium_taxi",
      "last_appearance": "2024-01-15T23:59:59.000Z"
    },
    {
      "region": "Turin",
      "datasource": "cheap_mobile",
      "last_appearance": "2024-01-15T20:30:00.000Z"
    }
  ],
  "region_with_latest_datasource": "Prague"
}
```

#### GET /analytics/datasource-regions/{datasource_name}
Get all regions where a specific datasource has appeared (Bonus Question 2).

**Example:** `/analytics/datasource-regions/cheap_mobile`

**Response:**
```json
{
  "datasource": "cheap_mobile",
  "regions": ["Prague", "Turin", "Hamburg", "Vienna"]
}
```

#### GET /analytics/performance-metrics
Get system performance metrics for scalability monitoring.

**Response:**
```json
{
  "total_trips": 2500000,
  "total_trip_groups": 15000,
  "total_weekly_summaries": 500,
  "total_regions": 25,
  "total_datasources": 8,
  "latest_trip": "2024-01-15T23:59:59.000Z",
  "earliest_trip": "2024-01-01T00:00:00.000Z",
  "scalability_status": "Good"
}
```

#### GET /analytics/time-distribution/{region}
Get trip distribution by time of day for a specific region.

**Response:**
```json
{
  "region": "Prague",
  "time_distribution": {
    "night_trips": 500,
    "morning_trips": 4000,
    "afternoon_trips": 6000,
    "evening_trips": 4500
  }
}
```

#### GET /analytics/popular-routes
Get most popular routes (origin-destination pairs).

**Parameters:**
- `region` (optional): Filter by region
- `limit` (optional): Number of routes (default: 20)
- `min_trips` (optional): Minimum trips (default: 10)

**Response:**
```json
{
  "region_filter": "Prague",
  "routes": [
    {
      "region": "Prague",
      "origin": {
        "lat": 50.075,
        "lon": 14.438
      },
      "destination": {
        "lat": 50.060,
        "lon": 14.466
      },
      "trip_count": 1250,
      "datasource_count": 3,
      "first_trip": "2024-01-01T08:00:00.000Z",
      "last_trip": "2024-01-15T18:30:00.000Z"
    }
  ],
  "limit": 20,
  "min_trips": 10
}
```

#### GET /analytics/weekly-growth/{region}
Get weekly growth analysis for a region.

**Parameters:**
- `weeks_back` (optional): Number of weeks to analyze (default: 12)

**Response:**
```json
{
  "region": "Prague",
  "weeks_analyzed": 12,
  "growth_data": [
    {
      "year": 2024,
      "week_number": 3,
      "total_trips": 1200,
      "prev_week_trips": 1000,
      "growth_percentage": 20.0
    }
  ]
}
```

## Error Handling

### Error Response Format

```json
{
  "detail": "Error message description",
  "error_code": "SPECIFIC_ERROR_CODE",
  "timestamp": "2024-01-15T10:30:00.000Z"
}
```

### HTTP Status Codes

| Status Code | Description |
|-------------|-------------|
| 200 | Success |
| 400 | Bad Request (invalid parameters) |
| 404 | Not Found (resource doesn't exist) |
| 413 | Payload Too Large (file size exceeded) |
| 422 | Unprocessable Entity (validation error) |
| 429 | Too Many Requests (rate limit exceeded) |
| 500 | Internal Server Error |

### Common Errors

#### File Upload Errors
```json
{
  "detail": "Only CSV files are supported",
  "error_code": "INVALID_FILE_TYPE"
}
```

```json
{
  "detail": "File size (150MB) exceeds maximum allowed size (100MB)",
  "error_code": "FILE_TOO_LARGE"
}
```

#### Validation Errors
```json
{
  "detail": "Either bounding_box or region must be provided",
  "error_code": "MISSING_REQUIRED_PARAMETER"
}
```

#### Job Errors
```json
{
  "detail": "Job not found",
  "error_code": "JOB_NOT_FOUND"
}
```

## Rate Limiting

When rate limits are exceeded:

```json
{
  "detail": "Rate limit exceeded. Try again later.",
  "error_code": "RATE_LIMIT_EXCEEDED",
  "retry_after": 60
}
```

## WebSocket/SSE Support

### Server-Sent Events (SSE)

The `/ingest/{job_id}/stream` endpoint uses Server-Sent Events for real-time updates:

```javascript
const eventSource = new EventSource('/ingest/job-123/stream');

eventSource.onmessage = function(event) {
  const data = JSON.parse(event.data);
  console.log('Job progress:', data.progress_percent);

  if (data.status === 'completed' || data.status === 'failed') {
    eventSource.close();
  }
};

eventSource.onerror = function(event) {
  console.error('SSE error:', event);
};
```

## SDK Examples

### Python
```python
import requests
import json

# Upload file
with open('trips.csv', 'rb') as f:
    response = requests.post(
        'http://localhost:8000/ingest',
        files={'file': f}
    )
    job_data = response.json()
    job_id = job_data['job_id']

# Monitor progress
status_response = requests.get(f'http://localhost:8000/ingest/{job_id}/status')
print(status_response.json())

# Get analytics
analytics_response = requests.post(
    'http://localhost:8000/analytics/weekly-trips',
    json={'region': 'Prague'}
)
print(analytics_response.json())
```

### JavaScript
```javascript
// Upload file
const formData = new FormData();
formData.append('file', fileInput.files[0]);

fetch('/ingest', {
  method: 'POST',
  body: formData
})
.then(response => response.json())
.then(data => {
  console.log('Job started:', data.job_id);

  // Stream updates
  const eventSource = new EventSource(`/ingest/${data.job_id}/stream`);
  eventSource.onmessage = function(event) {
    const update = JSON.parse(event.data);
    updateProgressBar(update.progress_percent);
  };
});

// Get analytics
fetch('/analytics/weekly-trips', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    region: 'Prague'
  })
})
.then(response => response.json())
.then(data => {
  console.log('Weekly average:', data.weekly_average);
});
```

### cURL Examples

```bash
# Upload file
curl -X POST "http://localhost:8000/ingest" \
  -F "file=@trips_data.csv"

# Check job status
curl "http://localhost:8000/ingest/550e8400-e29b-41d4-a716-446655440000/status"

# Stream job updates
curl -N "http://localhost:8000/ingest/550e8400-e29b-41d4-a716-446655440000/stream"

# Get weekly analytics
curl -X POST "http://localhost:8000/analytics/weekly-trips" \
  -H "Content-Type: application/json" \
  -d '{"region": "Prague"}'

# Get trip groups
curl "http://localhost:8000/analytics/trip-groups?limit=10&min_trip_count=50"

# Answer bonus questions
curl "http://localhost:8000/analytics/region-comparison"
curl "http://localhost:8000/analytics/datasource-regions/cheap_mobile"
```

## Interactive Documentation

The API provides interactive documentation through FastAPI's automatic OpenAPI integration:

- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`
- **OpenAPI JSON**: `http://localhost:8000/openapi.json`

## Monitoring and Observability

### Metrics Endpoint
The API exposes Prometheus-compatible metrics at `/metrics` (if enabled):

```
# HELP http_requests_total Total HTTP requests
# TYPE http_requests_total counter
http_requests_total{method="GET",endpoint="/health"} 1500

# HELP ingestion_jobs_total Total ingestion jobs
# TYPE ingestion_jobs_total counter
ingestion_jobs_total{status="completed"} 45
ingestion_jobs_total{status="failed"} 3

# HELP trip_processing_duration_seconds Time spent processing trips
# TYPE trip_processing_duration_seconds histogram
trip_processing_duration_seconds_bucket{le="1.0"} 100
trip_processing_duration_seconds_bucket{le="5.0"} 450
```

### Health Check Monitoring
Set up monitoring systems to regularly check:
- `GET /health` - Basic health
- `GET /health/detailed` - Comprehensive health with dependencies
- `GET /health/metrics` - System metrics

## Performance Considerations

### Optimization Tips

1. **Batch Uploads**: Upload larger files less frequently rather than many small files
2. **Chunking**: Adjust chunk size based on available memory (default: 10,000 rows)
3. **Caching**: Analytics results are cached for 1 hour by default
4. **Indexing**: Database includes optimized indexes for spatial and temporal queries

### Scalability

The API is designed to handle:
- **100M+ trip records** through optimized database design
- **Concurrent uploads** via async processing
- **Real-time monitoring** without polling overhead
- **Geographic queries** via spatial indexing

## Security

### Production Recommendations

1. **Enable HTTPS** with valid SSL certificates
2. **Implement authentication** (API keys, JWT, OAuth)
3. **Set up rate limiting** per user/IP
4. **Enable CORS** for specific domains only
5. **Input validation** for all user data
6. **SQL injection protection** via parameterized queries
7. **File upload scanning** for malicious content

### CORS Configuration
```python
# In production, restrict CORS origins
CORS_ORIGINS = [
    "https://your-frontend-domain.com",
    "https://admin.your-domain.com"
]
```