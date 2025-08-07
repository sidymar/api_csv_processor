# Entity Relationship Diagram

## Database Schema Overview

```mermaid
erDiagram
    TRIPS ||--o{ TRIP_GROUPS : "grouped_by"
    TRIPS ||--o{ WEEKLY_TRIP_SUMMARIES : "aggregated_into"
    TRIPS }o--|| REGIONS : "belongs_to"
    TRIPS }o--|| DATASOURCES : "sourced_from"
    REGIONS ||--o{ DATASOURCES : "contains"
    INGESTION_JOBS ||--o{ TRIPS : "creates"

    TRIPS {
        int id PK
        string region FK
        float origin_coord_lat
        float origin_coord_lon
        float destination_coord_lat
        float destination_coord_lon
        datetime datetime
        string datasource FK
        int hour_of_day
        int day_of_week
        int week_number
        int year
        string origin_geohash
        string destination_geohash
        datetime created_at
        datetime updated_at
    }

    REGIONS {
        int id PK
        string name UK
        float min_lat
        float max_lat
        float min_lon
        float max_lon
        int total_trips
        datetime first_trip_date
        datetime last_trip_date
        datetime created_at
        datetime updated_at
    }

    DATASOURCES {
        int id PK
        string name
        string region FK
        int total_trips
        datetime first_appearance
        datetime last_appearance
        datetime created_at
        datetime updated_at
    }

    TRIP_GROUPS {
        int id PK
        string region FK
        float origin_lat_rounded
        float origin_lon_rounded
        float dest_lat_rounded
        float dest_lon_rounded
        int hour_group
        int trip_count
        float avg_trip_duration
        datetime first_seen
        datetime created_at
        datetime updated_at
    }

    WEEKLY_TRIP_SUMMARIES {
        int id PK
        string region FK
        int year
        int week_number
        int total_trips
        int unique_origins
        int unique_destinations
        int morning_trips
        int afternoon_trips
        int evening_trips
        int night_trips
        float min_lat
        float max_lat
        float min_lon
        float max_lon
        datetime created_at
        datetime updated_at
    }

    INGESTION_JOBS {
        string id PK
        string filename
        string status
        int total_rows
        int processed_rows
        int successful_rows
        int failed_rows
        datetime started_at
        datetime completed_at
        text error_message
        text error_details
        int chunk_size
        string created_by
        datetime created_at
        datetime updated_at
    }
```

## Table Relationships

### Primary Tables

#### 1. **trips** (Core Data Table)
- **Purpose**: Stores individual trip records
- **Relationships**:
  - Many-to-One with `regions`
  - Many-to-One with `datasources`
  - One-to-Many with aggregation tables
- **Indexes**: Optimized for spatial and temporal queries

#### 2. **regions** (Reference Table)
- **Purpose**: Defines geographical regions
- **Relationships**: One-to-Many with `trips`, `datasources`
- **Features**: Includes bounding box coordinates, statistics

#### 3. **datasources** (Reference Table)
- **Purpose**: Tracks data sources per region
- **Relationships**: One-to-Many with `trips`
- **Features**: Tracks appearance timeframes, trip counts

### Aggregation Tables (Performance Optimization)

#### 4. **trip_groups** (Pre-computed Aggregation)
- **Purpose**: Groups similar trips for O(1) analytics
- **Grouping Criteria**:
  - Rounded coordinates (~100m precision)
  - Time of day groups (4 periods)
  - Region
- **Benefits**: Fast retrieval of trip patterns

#### 5. **weekly_trip_summaries** (Pre-computed Aggregation)
- **Purpose**: Weekly statistics for quick analytics
- **Features**: Time distribution, geographic bounds
- **Benefits**: O(1) weekly average calculations

### Operational Tables

#### 6. **ingestion_jobs** (Job Tracking)
- **Purpose**: Monitors data ingestion processes
- **Features**: Progress tracking, error handling
- **Benefits**: Real-time job monitoring, debugging

## Key Design Decisions

### 1. **Denormalized Fields in trips**
```