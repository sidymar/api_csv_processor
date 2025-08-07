-- ============================================================================
-- BONUS QUESTION 1: From the two most commonly appearing regions, which is the latest datasource?
-- ============================================================================

-- Method 1: Direct approach
WITH top_regions AS (
    SELECT
        region,
        COUNT(*) as trip_count,
        ROW_NUMBER() OVER (ORDER BY COUNT(*) DESC) as rank
    FROM trips
    GROUP BY region
    ORDER BY trip_count DESC
    LIMIT 2
),
latest_datasources AS (
    SELECT
        d.region,
        d.name as datasource,
        d.last_appearance,
        ROW_NUMBER() OVER (PARTITION BY d.region ORDER BY d.last_appearance DESC) as latest_rank
    FROM datasources d
    INNER JOIN top_regions tr ON d.region = tr.region
)
SELECT
    tr.region,
    tr.trip_count,
    lds.datasource as latest_datasource,
    lds.last_appearance,
    CASE
        WHEN lds.last_appearance = (SELECT MAX(last_appearance) FROM latest_datasources WHERE latest_rank = 1)
        THEN 'This region has the latest datasource'
        ELSE 'Not the latest'
    END as is_latest
FROM top_regions tr
LEFT JOIN latest_datasources lds ON tr.region = lds.region AND lds.latest_rank = 1
ORDER BY tr.trip_count DESC;

-- Method 2: Alternative more detailed query
WITH region_stats AS (
    SELECT
        region,
        COUNT(*) as total_trips,
        DENSE_RANK() OVER (ORDER BY COUNT(*) DESC) as region_rank
    FROM trips
    GROUP BY region
),
top_two_regions AS (
    SELECT region, total_trips
    FROM region_stats
    WHERE region_rank <= 2
),
latest_by_region AS (
    SELECT
        d.region,
        d.name as latest_datasource,
        d.last_appearance,
        d.total_trips as datasource_trips,
        ROW_NUMBER() OVER (ORDER BY d.last_appearance DESC) as overall_latest_rank
    FROM datasources d
    INNER JOIN top_two_regions ttr ON d.region = ttr.region
    WHERE d.last_appearance = (
        SELECT MAX(d2.last_appearance)
        FROM datasources d2
        WHERE d2.region = d.region
    )
)
SELECT
    region,
    latest_datasource,
    last_appearance,
    datasource_trips,
    CASE WHEN overall_latest_rank = 1 THEN 'YES' ELSE 'NO' END as has_latest_datasource
FROM latest_by_region
ORDER BY last_appearance DESC;

-- ============================================================================
-- BONUS QUESTION 2: What regions has the "cheap_mobile" datasource appeared in?
-- ============================================================================

-- Basic query
SELECT DISTINCT
    d.region,
    d.total_trips,
    d.first_appearance,
    d.last_appearance,
    -- Additional context about the datasource in this region
    CASE
        WHEN d.last_appearance >= (CURRENT_DATE - INTERVAL '30 days') THEN 'Recent'
        WHEN d.last_appearance >= (CURRENT_DATE - INTERVAL '90 days') THEN 'Moderately Recent'
        ELSE 'Older'
    END as recency_status
FROM datasources d
WHERE d.name = 'cheap_mobile'
ORDER BY d.last_appearance DESC, d.total_trips DESC;

-- Enhanced version with additional statistics
SELECT
    d.region,
    d.total_trips as cheap_mobile_trips,
    d.first_appearance,
    d.last_appearance,
    -- Calculate what percentage of region's trips are from cheap_mobile
    ROUND(
        (d.total_trips::DECIMAL / r.total_trips::DECIMAL) * 100, 2
    ) as percentage_of_region_trips,
    -- Rank this datasource within the region
    (
        SELECT COUNT(*) + 1
        FROM datasources d2
        WHERE d2.region = d.region
        AND d2.total_trips > d.total_trips
    ) as datasource_rank_in_region,
    -- Days since last appearance
    EXTRACT(DAY FROM (CURRENT_DATE - d.last_appearance::date)) as days_since_last_trip
FROM datasources d
INNER JOIN regions r ON d.region = r.name
WHERE d.name = 'cheap_mobile'
ORDER BY d.total_trips DESC;

-- ============================================================================
-- ADDITIONAL ANALYTICAL QUERIES
-- ============================================================================

-- Query 3: Get trip distribution by time of day for each region
SELECT
    region,
    SUM(CASE WHEN hour_of_day BETWEEN 0 AND 5 THEN 1 ELSE 0 END) as night_trips,
    SUM(CASE WHEN hour_of_day BETWEEN 6 AND 11 THEN 1 ELSE 0 END) as morning_trips,
    SUM(CASE WHEN hour_of_day BETWEEN 12 AND 17 THEN 1 ELSE 0 END) as afternoon_trips,
    SUM(CASE WHEN hour_of_day BETWEEN 18 AND 23 THEN 1 ELSE 0 END) as evening_trips,
    COUNT(*) as total_trips,
    -- Calculate percentages
    ROUND((SUM(CASE WHEN hour_of_day BETWEEN 6 AND 11 THEN 1 ELSE 0 END)::DECIMAL / COUNT(*)::DECIMAL) * 100, 2) as morning_percentage
FROM trips
GROUP BY region
ORDER BY total_trips DESC;

-- Query 4: Find the most active routes (origin-destination pairs)
SELECT
    region,
    ROUND(origin_coord_lat::numeric, 3) as origin_lat,
    ROUND(origin_coord_lon::numeric, 3) as origin_lon,
    ROUND(destination_coord_lat::numeric, 3) as dest_lat,
    ROUND(destination_coord_lon::numeric, 3) as dest_lon,
    COUNT(*) as trip_count,
    COUNT(DISTINCT datasource) as datasource_count,
    MIN(datetime) as first_trip,
    MAX(datetime) as last_trip,
    -- Calculate average distance if needed
    AVG(calculate_distance(
        origin_coord_lat, origin_coord_lon,
        destination_coord_lat, destination_coord_lon
    )) as avg_distance_km
FROM trips
GROUP BY region,
         ROUND(origin_coord_lat::numeric, 3),
         ROUND(origin_coord_lon::numeric, 3),
         ROUND(destination_coord_lat::numeric, 3),
         ROUND(destination_coord_lon::numeric, 3)
HAVING COUNT(*) > 10  -- Only routes with significant traffic
ORDER BY trip_count DESC
LIMIT 20;

-- Query 5: Weekly growth analysis
WITH weekly_growth AS (
    SELECT
        region,
        year,
        week_number,
        total_trips,
        LAG(total_trips) OVER (
            PARTITION BY region
            ORDER BY year, week_number
        ) as prev_week_trips
    FROM weekly_trip_summaries
    WHERE year >= EXTRACT(year FROM CURRENT_DATE) - 1  -- Last year of data
)
SELECT
    region,
    year,
    week_number,
    total_trips,
    prev_week_trips,
    CASE
        WHEN prev_week_trips IS NULL THEN NULL
        WHEN prev_week_trips = 0 THEN NULL
        ELSE ROUND(
            ((total_trips - prev_week_trips)::DECIMAL / prev_week_trips::DECIMAL) * 100, 2
        )
    END as growth_percentage,
    -- Running total for the year
    SUM(total_trips) OVER (
        PARTITION BY region, year
        ORDER BY week_number
        ROWS UNBOUNDED PRECEDING
    ) as year_to_date_trips
FROM weekly_growth
ORDER BY region, year DESC, week_number DESC;

-- Query 6: Datasource competition analysis
SELECT
    region,
    COUNT(DISTINCT name) as datasource_count,
    MAX(last_appearance) as most_recent_activity,
    STRING_AGG(name, ', ' ORDER BY total_trips DESC) as datasources_by_popularity,
    -- Market share of top datasource
    ROUND(
        (MAX(total_trips)::DECIMAL / SUM(total_trips)::DECIMAL) * 100, 2
    ) as top_datasource_market_share
FROM datasources
GROUP BY region
ORDER BY datasource_count DESC, most_recent_activity DESC;

-- Query 7: Temporal patterns analysis
SELECT
    region,
    EXTRACT(dow FROM datetime) as day_of_week,
    CASE EXTRACT(dow FROM datetime)
        WHEN 0 THEN 'Sunday'
        WHEN 1 THEN 'Monday'
        WHEN 2 THEN 'Tuesday'
        WHEN 3 THEN 'Wednesday'
        WHEN 4 THEN 'Thursday'
        WHEN 5 THEN 'Friday'
        WHEN 6 THEN 'Saturday'
    END as day_name,
    COUNT(*) as trip_count,
    AVG(COUNT(*)) OVER (PARTITION BY region) as avg_daily_trips
FROM trips
GROUP BY region, EXTRACT(dow FROM datetime)
ORDER BY region, day_of_week;