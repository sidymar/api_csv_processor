-- database/scripts/init.sql - Database Initialization
-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "btree_gin";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";

-- Create custom function for distance calculation
CREATE OR REPLACE FUNCTION calculate_distance(
    lat1 float,
    lon1 float,
    lat2 float,
    lon2 float
) RETURNS float AS $$
BEGIN
    -- Haversine formula for calculating distance between two points
    RETURN acos(
        sin(radians(lat1)) * sin(radians(lat2)) +
        cos(radians(lat1)) * cos(radians(lat2)) * cos(radians(lon2 - lon1))
    ) * 6371; -- Earth's radius in km
END;
$$ LANGUAGE plpgsql;

-- Create function for geohash encoding (simplified)
CREATE OR REPLACE FUNCTION simple_geohash(
    lat float,
    lon float,
    precision_digits int DEFAULT 8
) RETURNS text AS $$
DECLARE
    lat_range_min float := -90.0;
    lat_range_max float := 90.0;
    lon_range_min float := -180.0;
    lon_range_max float := 180.0;
    geohash text := '';
    bit_count int := 0;
    current_bit int := 0;
    even_bit boolean := true;
    lat_mid float;
    lon_mid float;
BEGIN
    WHILE length(geohash) < precision_digits LOOP
        IF even_bit THEN
            -- Process longitude
            lon_mid := (lon_range_min + lon_range_max) / 2;
            IF lon >= lon_mid THEN
                current_bit := current_bit | (1 << (4 - bit_count));
                lon_range_min := lon_mid;
            ELSE
                lon_range_max := lon_mid;
            END IF;
        ELSE
            -- Process latitude
            lat_mid := (lat_range_min + lat_range_max) / 2;
            IF lat >= lat_mid THEN
                current_bit := current_bit | (1 << (4 - bit_count));
                lat_range_min := lat_mid;
            ELSE
                lat_range_max := lat_mid;
            END IF;
        END IF;

        even_bit := NOT even_bit;
        bit_count := bit_count + 1;

        IF bit_count = 5 THEN
            geohash := geohash || CASE current_bit
                WHEN 0 THEN '0'
                WHEN 1 THEN '1'
                WHEN 2 THEN '2'
                WHEN 3 THEN '3'
                WHEN 4 THEN '4'
                WHEN 5 THEN '5'
                WHEN 6 THEN '6'
                WHEN 7 THEN '7'
                WHEN 8 THEN '8'
                WHEN 9 THEN '9'
                WHEN 10 THEN 'b'
                WHEN 11 THEN 'c'
                WHEN 12 THEN 'd'
                WHEN 13 THEN 'e'
                WHEN 14 THEN 'f'
                WHEN 15 THEN 'g'
                WHEN 16 THEN 'h'
                WHEN 17 THEN 'j'
                WHEN 18 THEN 'k'
                WHEN 19 THEN 'm'
                WHEN 20 THEN 'n'
                WHEN 21 THEN 'p'
                WHEN 22 THEN 'q'
                WHEN 23 THEN 'r'
                WHEN 24 THEN 's'
                WHEN 25 THEN 't'
                WHEN 26 THEN 'u'
                WHEN 27 THEN 'v'
                WHEN 28 THEN 'w'
                WHEN 29 THEN 'x'
                WHEN 30 THEN 'y'
                WHEN 31 THEN 'z'
                ELSE '0'
            END;
            bit_count := 0;
            current_bit := 0;
        END IF;
    END LOOP;

    RETURN geohash;
END;
$$ LANGUAGE plpgsql;

-- Create optimized indexes after table creation
-- Note: These will be created by SQLAlchemy, but we can add custom ones here

-- Performance monitoring view
CREATE OR REPLACE VIEW trip_performance_stats AS
SELECT
    schemaname,
    tablename,
    attname,
    n_distinct,
    correlation,
    most_common_vals,
    most_common_freqs
FROM pg_stats
WHERE schemaname = 'public'
  AND tablename IN ('trips', 'trip_groups', 'weekly_trip_summaries', 'regions', 'datasources')
ORDER BY tablename, attname;

-- Create materialized view for fast region statistics
CREATE MATERIALIZED VIEW IF NOT EXISTS region_statistics AS
SELECT
    region,
    COUNT(*) as total_trips,
    COUNT(DISTINCT datasource) as datasource_count,
    MIN(datetime) as first_trip,
    MAX(datetime) as last_trip,
    MIN(origin_coord_lat) as min_origin_lat,
    MAX(origin_coord_lat) as max_origin_lat,
    MIN(origin_coord_lon) as min_origin_lon,
    MAX(origin_coord_lon) as max_origin_lon,
    MIN(destination_coord_lat) as min_dest_lat,
    MAX(destination_coord_lat) as max_dest_lat,
    MIN(destination_coord_lon) as min_dest_lon,
    MAX(destination_coord_lon) as max_dest_lon
FROM trips
GROUP BY region;

-- Create unique index on materialized view
CREATE UNIQUE INDEX IF NOT EXISTS idx_region_statistics_region
ON region_statistics (region);

-- Refresh function for materialized view
CREATE OR REPLACE FUNCTION refresh_region_statistics()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY region_statistics;
END;
$$ LANGUAGE plpgsql;

-- Create a scheduled job to refresh materialized view (requires pg_cron extension)
-- SELECT cron.schedule('refresh-region-stats', '0 */6 * * *', 'SELECT refresh_region_statistics();');

-- Grant permissions
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO trips_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO trips_user;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO trips_user;