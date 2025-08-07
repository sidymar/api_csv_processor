-- Clear existing data (use with caution!)
-- TRUNCATE TABLE trips, trip_groups, weekly_trip_summaries, regions, datasources, ingestion_jobs CASCADE;

-- ============================================================================
-- SAMPLE REGIONS
-- ============================================================================
INSERT INTO regions (name, min_lat, max_lat, min_lon, max_lon, total_trips, first_trip_date, last_trip_date, created_at, updated_at) VALUES
('Prague', 49.9, 50.2, 14.0, 14.8, 0, NOW() - INTERVAL '30 days', NOW(), NOW(), NOW()),
('Turin', 44.9, 45.2, 7.4, 7.9, 0, NOW() - INTERVAL '25 days', NOW(), NOW(), NOW()),
('Hamburg', 53.4, 53.7, 9.8, 10.2, 0, NOW() - INTERVAL '20 days', NOW(), NOW(), NOW()),
('Madrid', 40.3, 40.5, -3.8, -3.5, 0, NOW() - INTERVAL '15 days', NOW(), NOW(), NOW()),
('Vienna', 48.1, 48.3, 16.2, 16.5, 0, NOW() - INTERVAL '10 days', NOW(), NOW(), NOW());

-- ============================================================================
-- SAMPLE DATASOURCES
-- ============================================================================
INSERT INTO datasources (name, region, total_trips, first_appearance, last_appearance, created_at, updated_at) VALUES
-- Prague datasources
('cheap_mobile', 'Prague', 150, NOW() - INTERVAL '30 days', NOW() - INTERVAL '2 days', NOW(), NOW()),
('premium_taxi', 'Prague', 200, NOW() - INTERVAL '28 days', NOW() - INTERVAL '1 day', NOW(), NOW()),
('city_transport', 'Prague', 300, NOW() - INTERVAL '25 days', NOW(), NOW(), NOW()),

-- Turin datasources
('cheap_mobile', 'Turin', 120, NOW() - INTERVAL '25 days', NOW() - INTERVAL '3 days', NOW(), NOW()),
('metro_app', 'Turin', 180, NOW() - INTERVAL '20 days', NOW(), NOW(), NOW()),
('bike_share', 'Turin', 90, NOW() - INTERVAL '15 days', NOW() - INTERVAL '1 day', NOW(), NOW()),

-- Hamburg datasources
('hvv_transport', 'Hamburg', 250, NOW() - INTERVAL '20 days', NOW(), NOW(), NOW()),
('uber_de', 'Hamburg', 100, NOW() - INTERVAL '18 days', NOW() - INTERVAL '2 days', NOW(), NOW()),
('cheap_mobile', 'Hamburg', 80, NOW() - INTERVAL '10 days', NOW() - INTERVAL '5 days', NOW(), NOW()),

-- Madrid datasources
('metro_madrid', 'Madrid', 320, NOW() - INTERVAL '15 days', NOW(), NOW(), NOW()),
('cabify', 'Madrid', 150, NOW() - INTERVAL '12 days', NOW() - INTERVAL '1 day', NOW(), NOW()),

-- Vienna datasources
('wiener_linien', 'Vienna', 200, NOW() - INTERVAL '10 days', NOW(), NOW(), NOW()),
('cheap_mobile', 'Vienna', 60, NOW() - INTERVAL '8 days', NOW() - INTERVAL '4 days', NOW(), NOW());

-- ============================================================================
-- SAMPLE TRIPS
-- ============================================================================

-- Prague trips
INSERT INTO trips (region, origin_coord_lat, origin_coord_lon, destination_coord_lat, destination_coord_lon, datetime, datasource, hour_of_day, day_of_week, week_number, year, origin_geohash, destination_geohash, created_at, updated_at)
SELECT
    'Prague',
    50.0755 + (random() - 0.5) * 0.1, -- Origin around Prague center
    14.4378 + (random() - 0.5) * 0.2,
    50.0755 + (random() - 0.5) * 0.15, -- Destination in Prague area
    14.4378 + (random() - 0.5) * 0.25,
    NOW() - INTERVAL '30 days' + (random() * INTERVAL '28 days'), -- Random time in last 30 days
    CASE (random() * 3)::int
        WHEN 0 THEN 'cheap_mobile'
        WHEN 1 THEN 'premium_taxi'
        ELSE 'city_transport'
    END,
    (random() * 24)::int, -- Random hour
    EXTRACT(dow FROM (NOW() - INTERVAL '30 days' + (random() * INTERVAL '28 days')))::int,
    EXTRACT(week FROM (NOW() - INTERVAL '30 days' + (random() * INTERVAL '28 days')))::int,
    EXTRACT(year FROM (NOW() - INTERVAL '30 days' + (random() * INTERVAL '28 days')))::int,
    'u2ryku6p', -- Simplified geohash for Prague
    'u2ryku6q',
    NOW(),
    NOW()
FROM generate_series(1, 650); -- 650 trips for Prague

-- Turin trips
INSERT INTO trips (region, origin_coord_lat, origin_coord_lon, destination_coord_lat, destination_coord_lon, datetime, datasource, hour_of_day, day_of_week, week_number, year, origin_geohash, destination_geohash, created_at, updated_at)
SELECT
    'Turin',
    45.0703 + (random() - 0.5) * 0.1, -- Origin around Turin center
    7.6869 + (random() - 0.5) * 0.2,
    45.0703 + (random() - 0.5) * 0.15, -- Destination in Turin area
    7.6869 + (random() - 0.5) * 0.25,
    NOW() - INTERVAL '25 days' + (random() * INTERVAL '23 days'),
    CASE (random() * 3)::int
        WHEN 0 THEN 'cheap_mobile'
        WHEN 1 THEN 'metro_app'
        ELSE 'bike_share'
    END,
    (random() * 24)::int,
    EXTRACT(dow FROM (NOW() - INTERVAL '25 days' + (random() * INTERVAL '23 days')))::int,
    EXTRACT(week FROM (NOW() - INTERVAL '25 days' + (random() * INTERVAL '23 days')))::int,
    EXTRACT(year FROM (NOW() - INTERVAL '25 days' + (random() * INTERVAL '23 days')))::int,
    'u0nd9h4p',
    'u0nd9h4q',
    NOW(),
    NOW()
FROM generate_series(1, 390); -- 390 trips for Turin

-- Hamburg trips
INSERT INTO trips (region, origin_coord_lat, origin_coord_lon, destination_coord_lat, destination_coord_lon, datetime, datasource, hour_of_day, day_of_week, week_number, year, origin_geohash, destination_geohash, created_at, updated_at)
SELECT
    'Hamburg',
    53.5511 + (random() - 0.5) * 0.1, -- Origin around Hamburg center
    9.9937 + (random() - 0.5) * 0.2,
    53.5511 + (random() - 0.5) * 0.15, -- Destination in Hamburg area
    9.9937 + (random() - 0.5) * 0.25,
    NOW() - INTERVAL '20 days' + (random() * INTERVAL '18 days'),
    CASE (random() * 3)::int
        WHEN 0 THEN 'hvv_transport'
        WHEN 1 THEN 'uber_de'
        ELSE 'cheap_mobile'
    END,
    (random() * 24)::int,
    EXTRACT(dow FROM (NOW() - INTERVAL '20 days' + (random() * INTERVAL '18 days')))::int,
    EXTRACT(week FROM (NOW() - INTERVAL '20 days' + (random() * INTERVAL '18 days')))::int,
    EXTRACT(year FROM (NOW() - INTERVAL '20 days' + (random() * INTERVAL '18 days')))::int,
    'u1x0v3k2',
    'u1x0v3k3',
    NOW(),
    NOW()
FROM generate_series(1, 430); -- 430 trips for Hamburg

-- Madrid trips
INSERT INTO trips (region, origin_coord_lat, origin_coord_lon, destination_coord_lat, destination_coord_lon, datetime, datasource, hour_of_day, day_of_week, week_number, year, origin_geohash, destination_geohash, created_at, updated_at)
SELECT
    'Madrid',
    40.4168 + (random() - 0.5) * 0.1, -- Origin around Madrid center
    -3.7038 + (random() - 0.5) * 0.2,
    40.4168 + (random() - 0.5) * 0.15, -- Destination in Madrid area
    -3.7038 + (random() - 0.5) * 0.25,
    NOW() - INTERVAL '15 days' + (random() * INTERVAL '13 days'),
    CASE (random() * 2)::int
        WHEN 0 THEN 'metro_madrid'
        ELSE 'cabify'
    END,
    (random() * 24)::int,
    EXTRACT(dow FROM (NOW() - INTERVAL '15 days' + (random() * INTERVAL '13 days')))::int,
    EXTRACT(week FROM (NOW() - INTERVAL '15 days' + (random() * INTERVAL '13 days')))::int,
    EXTRACT(year FROM (NOW() - INTERVAL '15 days' + (random() * INTERVAL '13 days')))::int,
    'ezjmhp4u',
    'ezjmhp4v',
    NOW(),
    NOW()
FROM generate_series(1, 470); -- 470 trips for Madrid

-- Vienna trips
INSERT INTO trips (region, origin_coord_lat, origin_coord_lon, destination_coord_lat, destination_coord_lon, datetime, datasource, hour_of_day, day_of_week, week_number, year, origin_geohash, destination_geohash, created_at, updated_at)
SELECT
    'Vienna',