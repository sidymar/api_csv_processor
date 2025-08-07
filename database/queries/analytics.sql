-- database/queries/analytics.sql - Common Analytics Queries

-- ============================================================================
-- WEEKLY TRIP ANALYTICS
-- ============================================================================

-- Get weekly averages by region
SELECT
    region,
    AVG(total_trips) as weekly_average,
    MIN(total_trips) as min_weekly,
    MAX(total_trips) as max_weekly,
    STDDEV(total_trips) as weekly_stddev,
    COUNT(*) as weeks_of_data
FROM weekly_trip_summaries
GROUP BY region
ORDER BY weekly_average DESC;

-- Weekly trends with growth rates
WITH weekly_trends AS (
    SELECT
        region,
        year,
        week_number,
        total_trips,
        LAG(total_trips, 1) OVER (PARTITION BY region ORDER BY year, week_number) as prev_week,
        LAG(total_trips, 4) OVER (PARTITION BY region ORDER BY year, week_number) as four_weeks_ago
    FROM weekly_trip_summaries
)
SELECT
    region,
    year,
    week_number,
    total_trips,
    -- Week-over-week growth
    CASE
        WHEN prev_week IS NOT NULL AND prev_week > 0
        THEN ROUND(((total_trips - prev_week)::DECIMAL / prev_week::DECIMAL) * 100, 2)
        ELSE NULL
    END as wow_growth_percent,
    -- 4-week growth
    CASE
        WHEN four_weeks_ago IS NOT NULL AND four_weeks_ago > 0
        THEN ROUND(((total_trips - four_weeks_ago)::DECIMAL / four_weeks_ago::DECIMAL) * 100, 2)
        ELSE NULL
    END as four_week_growth_percent
FROM weekly_trends
WHERE year >= EXTRACT(year FROM CURRENT_DATE) - 1
ORDER BY region, year DESC, week_number DESC;

-- ============================================================================
-- GEOGRAPHIC ANALYTICS
-- ============================================================================

-- Bounding box trip analysis
CREATE OR REPLACE FUNCTION get_trips_in_bounding_box(
    min_lat DECIMAL,
    max_lat DECIMAL,
    min_lon DECIMAL,
    max_lon DECIMAL
)
RETURNS TABLE (
    total_trips BIGINT,
    unique_regions INTEGER,
    date_range_days INTEGER,
    avg_daily_trips DECIMAL
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        COUNT(*)::BIGINT as total_trips,
        COUNT(DISTINCT region)::INTEGER as unique_regions,
        (MAX(datetime::date) - MIN(datetime::date))::INTEGER as date_range_days,
        ROUND(COUNT(*)::DECIMAL / GREATEST((MAX(datetime::date) - MIN(datetime::date))::INTEGER, 1), 2) as avg_daily_trips
    FROM trips
    WHERE (
        (origin_coord_lat BETWEEN min_lat AND max_lat AND origin_coord_lon BETWEEN min_lon AND max_lon)
        OR
        (destination_coord_lat BETWEEN min_lat AND max_lat AND destination_coord_lon BETWEEN min_lon AND max_lon)
    );
END;
$$ LANGUAGE plpgsql;

-- Regional coverage analysis
SELECT
    region,
    COUNT(*) as total_trips,
    MIN(origin_coord_lat) as min_origin_lat,
    MAX(origin_coord_lat) as max_origin_lat,
    MIN(origin_coord_lon) as min_origin_lon,
    MAX(origin_coord_lon) as max_origin_lon,
    MIN(destination_coord_lat) as min_dest_lat,
    MAX(destination_coord_lat) as max_dest_lat,
    MIN(destination_coord_lon) as min_dest_lon,
    MAX(destination_coord_lon) as max_dest_lon,
    -- Calculate bounding box area (approximate)
    (MAX(origin_coord_lat) - MIN(origin_coord_lat)) * (MAX(origin_coord_lon) - MIN(origin_coord_lon)) as bbox_area
FROM trips
GROUP BY region
ORDER BY total_trips DESC;

-- ============================================================================
-- TEMPORAL ANALYTICS
-- ============================================================================

-- Hourly distribution analysis
SELECT
    hour_of_day,
    COUNT(*) as total_trips,
    COUNT(DISTINCT region) as regions_active,
    AVG(COUNT(*)) OVER () as avg_hourly_trips,
    ROUND((COUNT(*)::DECIMAL / SUM(COUNT(*)) OVER ()) * 100, 2) as percentage_of_daily_trips
FROM trips
GROUP BY hour_of_day
ORDER BY hour_of_day;

-- Peak hours by region
WITH hourly_region_stats AS (
    SELECT
        region,
        hour_of_day,
        COUNT(*) as trips,
        RANK() OVER (PARTITION BY region ORDER BY COUNT(*) DESC) as hour_rank
    FROM trips
    GROUP BY region, hour_of_day
)
SELECT
    region,
    hour_of_day as peak_hour,
    trips as peak_hour_trips,
    ROUND((trips::DECIMAL / SUM(trips) OVER (PARTITION BY region)) * 100, 2) as percentage_of_region_trips
FROM hourly_region_stats
WHERE hour_rank = 1
ORDER BY peak_hour_trips DESC;

-- Seasonal patterns (if data spans multiple years)
SELECT
    EXTRACT(month FROM datetime) as month,
    CASE EXTRACT(month FROM datetime)
        WHEN 1 THEN 'January' WHEN 2 THEN 'February' WHEN 3 THEN 'March'
        WHEN 4 THEN 'April' WHEN 5 THEN 'May' WHEN 6 THEN 'June'
        WHEN 7 THEN 'July' WHEN 8 THEN 'August' WHEN 9 THEN 'September'
        WHEN 10 THEN 'October' WHEN 11 THEN 'November' WHEN 12 THEN 'December'
    END as month_name,
    COUNT(*) as total_trips,
    COUNT(DISTINCT region) as active_regions,
    AVG(COUNT(*)) OVER () as avg_monthly_trips
FROM trips
GROUP BY EXTRACT(month FROM datetime)
ORDER BY month;

-- ============================================================================
-- DATASOURCE ANALYTICS
-- ============================================================================

-- Datasource market share by region
WITH region_totals AS (
    SELECT region, SUM(total_trips) as region_total
    FROM datasources
    GROUP BY region
)
SELECT
    d.region,
    d.name as datasource,
    d.total_trips,
    ROUND((d.total_trips::DECIMAL / rt.region_total::DECIMAL) * 100, 2) as market_share_percent,
    d.first_appearance,
    d.last_appearance,
    EXTRACT(DAY FROM (d.last_appearance - d.first_appearance)) as active_days
FROM datasources d
JOIN region_totals rt ON d.region = rt.region
ORDER BY d.region, d.total_trips DESC;

-- Datasource lifecycle analysis
SELECT
    name as datasource,
    COUNT(DISTINCT region) as regions_present,
    SUM(total_trips) as total_trips_all_regions,
    MIN(first_appearance) as first_ever_appearance,
    MAX(last_appearance) as last_ever_appearance,
    EXTRACT(DAY FROM (MAX(last_appearance) - MIN(first_appearance))) as total_lifespan_days,
    ROUND(SUM(total_trips)::DECIMAL / COUNT(DISTINCT region)::DECIMAL, 2) as avg_trips_per_region
FROM datasources
GROUP BY name
ORDER BY total_trips_all_regions DESC;

-- ============================================================================
-- TRIP GROUP ANALYTICS
-- ============================================================================

-- Most popular trip patterns
SELECT
    region,
    origin_lat_rounded,
    origin_lon_rounded,
    dest_lat_rounded,
    dest_lon_rounded,
    CASE hour_group
        WHEN 0 THEN 'Night (0-5)'
        WHEN 1 THEN 'Morning (6-11)'
        WHEN 2 THEN 'Afternoon (12-17)'
        WHEN 3 THEN 'Evening (18-23)'
    END as time_period,
    trip_count,
    -- Calculate rough distance
    calculate_distance(
        origin_lat_rounded, origin_lon_rounded,
        dest_lat_rounded, dest_lon_rounded
    ) as estimated_distance_km
FROM trip_groups
WHERE trip_count > 50  -- Only significant patterns
ORDER BY trip_count DESC
LIMIT 50;

-- Trip pattern diversity by region
SELECT
    region,
    COUNT(*) as unique_patterns,
    SUM(trip_count) as total_trips,
    AVG(trip_count) as avg_trips_per_pattern,
    MAX(trip_count) as most_popular_pattern_trips,
    -- Calculate concentration index (Herfindahl-Hirschman Index)
    SUM(POWER(trip_count::DECIMAL / SUM(trip_count) OVER (PARTITION BY region), 2)) as concentration_index
FROM trip_groups
GROUP BY region
ORDER BY unique_patterns DESC;

-- ============================================================================
-- PERFORMANCE AND EFFICIENCY QUERIES
-- ============================================================================

-- Index usage analysis
SELECT
    schemaname,
    tablename,
    indexname,
    idx_scan,
    idx_tup_read,
    idx_tup_fetch
FROM pg_stat_user_indexes
WHERE schemaname = 'public'
ORDER BY idx_scan DESC;

-- Table size analysis
SELECT
    schemaname,
    tablename,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as total_size,
    pg_size_pretty(pg_relation_size(schemaname||'.'||tablename)) as table_size,
    pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename) - pg_relation_size(schemaname||'.'||tablename)) as index_size
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

-- Query performance monitoring
SELECT
    query,
    calls,
    total_time,
    mean_time,
    rows,
    100.0 * shared_blks_hit / nullif(shared_blks_hit + shared_blks_read, 0) AS hit_percent
FROM pg_stat_statements
WHERE query LIKE '%trips%'
ORDER BY mean_time DESC
LIMIT 20;