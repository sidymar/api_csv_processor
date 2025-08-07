-- Quick EXPLAINs for key paths used by the API

EXPLAIN (ANALYZE, BUFFERS)
WITH weekly_counts AS (
  SELECT year, week_number, COUNT(*) as week_trips
  FROM trips
  WHERE (origin_coord_lat BETWEEN 50.0 AND 50.2 AND origin_coord_lon BETWEEN 14.0 AND 14.5)
     OR (destination_coord_lat BETWEEN 50.0 AND 50.2 AND destination_coord_lon BETWEEN 14.0 AND 14.5)
  GROUP BY year, week_number
)
SELECT AVG(week_trips), SUM(week_trips), COUNT(*)
FROM weekly_counts;

EXPLAIN (ANALYZE, BUFFERS)
SELECT region, year, week_number,
       COUNT(*) as total_trips,
       COUNT(DISTINCT CONCAT(origin_coord_lat, ',', origin_coord_lon)) as unique_origins,
       COUNT(DISTINCT CONCAT(destination_coord_lat, ',', destination_coord_lon)) as unique_destinations
FROM trips
GROUP BY region, year, week_number;

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM trip_groups
WHERE trip_count >= 10
ORDER BY trip_count DESC
LIMIT 100;

