-- Bonus Question 1: From the two most commonly appearing regions, which is the latest datasource?
SELECT
    region,
    datasource,
    MAX(datetime) as latest_trip
FROM trips
WHERE region IN (
    SELECT region
    FROM trips
    GROUP BY region
    ORDER BY COUNT(*) DESC
    LIMIT 2
)
GROUP BY region, datasource
ORDER BY region, latest_trip DESC;

-- Bonus Question 2: What regions has the "cheap_mobile" datasource appeared in?
SELECT DISTINCT region
FROM trips
WHERE datasource = 'cheap_mobile'
ORDER BY region;
