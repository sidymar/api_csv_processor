
from sqlalchemy import text, func
from typing import Dict, List, Any, Optional
import logging


from api.models import TripGroup, WeeklyTripSummary, Region, DataSource

logger = logging.getLogger(__name__)

class AnalyticsService:
    """Analytics service for trip data analysis

    Args:
        db (Session): The database session.
        redis_manager (RedisManager): The Redis manager.
        min_lat (float): The minimum latitude of the bounding box.
        max_lat (float): The maximum latitude of the bounding box.
        min_lon (float): The minimum longitude of the bounding box.
        max_lon (float): The maximum longitude of the bounding box.
        region_name (str): The name of the region.
        limit (int): The limit of the number of trips to return.
        min_trips (int): The minimum number of trips to return.
    """
    def __init__(self, db, redis_manager):
        self.db = db
        self.redis_manager = redis_manager

    async def get_weekly_average_by_bounding_box(
        self,
        min_lat: float,
        max_lat: float,
        min_lon: float,
        max_lon: float
    ) -> Dict[str, Any]:
        """
        Get weekly average trips for a bounding box area
        Uses spatial indexing for performance at scale

        Args:
            min_lat (float): The minimum latitude of the bounding box.
            max_lat (float): The maximum latitude of the bounding box.
            min_lon (float): The minimum longitude of the bounding box.
            max_lon (float): The maximum longitude of the bounding box.

        Returns:
            Dict[str, Any]: A dictionary containing the weekly average, total trips, and weeks analyzed.
        """

        session = self.db
        try:
            # Query trips within bounding box
            query = text("""
            WITH weekly_counts AS (
                SELECT
                    year,
                    week_number,
                    COUNT(*) as week_trips
                FROM trips
                WHERE
                    (origin_coord_lat BETWEEN :min_lat AND :max_lat
                     AND origin_coord_lon BETWEEN :min_lon AND :max_lon)
                    OR
                    (destination_coord_lat BETWEEN :min_lat AND :max_lat
                     AND destination_coord_lon BETWEEN :min_lon AND :max_lon)
                GROUP BY year, week_number
            )
            SELECT
                AVG(week_trips) as weekly_average,
                SUM(week_trips) as total_trips,
                COUNT(*) as weeks_analyzed
            FROM weekly_counts
            """)

            result = session.execute(query, {
                'min_lat': min_lat,
                'max_lat': max_lat,
                'min_lon': min_lon,
                'max_lon': max_lon
            }).fetchone()

            if result and result[0] is not None:
                return {
                    'weekly_average': float(result[0]),
                    'total_trips': int(result[1]),
                    'weeks_analyzed': int(result[2])
                }
            else:
                return {
                    'weekly_average': 0.0,
                    'total_trips': 0,
                    'weeks_analyzed': 0
                }

        except Exception as e:
            logger.error(f"Error calculating weekly average by bounding box: {str(e)}")
            raise


    async def get_weekly_average_by_region(self, region_name: str) -> Dict[str, Any]:
        """
        Get weekly average trips for a specific region
        Uses pre-computed weekly summaries for O(1) performance

        Args:
            region_name (str): The name of the region.

        Returns:
            Dict[str, Any]: A dictionary containing the weekly average, total trips, and weeks analyzed.
        """

        session = self.db
        try:
            # Use pre-computed weekly summaries for better performance
            query = session.query(
                func.avg(WeeklyTripSummary.total_trips).label('weekly_average'),
                func.sum(WeeklyTripSummary.total_trips).label('total_trips'),
                func.count(WeeklyTripSummary.id).label('weeks_analyzed')
            ).filter(
                WeeklyTripSummary.region == region_name
            )

            result = query.first()

            if result and result.weekly_average is not None:
                return {
                    'weekly_average': float(result.weekly_average),
                    'total_trips': int(result.total_trips),
                    'weeks_analyzed': int(result.weeks_analyzed)
                }
            else:
                return {
                    'weekly_average': 0.0,
                    'total_trips': 0,
                    'weeks_analyzed': 0
                }

        except Exception as e:
            logger.error(f"Error calculating weekly average by region: {str(e)}")
            raise


    async def get_trip_groups(
        self,
        limit: int = 100,
        offset: int = 0,
        min_trip_count: int = 1
    ) -> List[Dict[str, Any]]:
        """
        Get grouped trips with similar origin, destination, and time of day
        Uses pre-computed trip groups for scalability

        Args:
            limit (int): The limit of the number of trips to return.
            offset (int): The offset of the trips to return.
            min_trip_count (int): The minimum number of trips to return.

        Returns:
            List[Dict[str, Any]]: A list of dictionaries containing the trip groups.
        """

        session = self.db
        try:
            query = session.query(TripGroup).filter(
                TripGroup.trip_count >= min_trip_count
            ).order_by(
                TripGroup.trip_count.desc()
            ).offset(offset).limit(limit)

            groups = []
            for group in query.all():
                # Determine time period name
                time_periods = {0: "Night (0-5)", 1: "Morning (6-11)",
                               2: "Afternoon (12-17)", 3: "Evening (18-23)"}

                groups.append({
                    'id': group.id,
                    'region': group.region,
                    'origin_area': {
                        'lat': group.origin_lat_rounded,
                        'lon': group.origin_lon_rounded
                    },
                    'destination_area': {
                        'lat': group.dest_lat_rounded,
                        'lon': group.dest_lon_rounded
                    },
                    'time_period': time_periods.get(group.hour_group, "Unknown"),
                    'trip_count': group.trip_count,
                    'first_seen': group.first_seen.isoformat() if group.first_seen else None,
                    'last_updated': group.last_updated.isoformat() if group.last_updated else None
                })

            return groups

        except Exception as e:
            logger.error(f"Error getting trip groups: {str(e)}")
            raise


    async def get_all_regions(self) -> List[Dict[str, Any]]:
        """Get all available regions with statistics

        Returns:
            List[Dict[str, Any]]: A list of dictionaries containing the regions.
        """
        session = self.db
        try:
            regions = session.query(Region).order_by(Region.total_trips.desc()).all()

            result = []
            for region in regions:
                result.append({
                    'name': region.name,
                    'total_trips': region.total_trips,
                    'first_trip_date': region.first_trip_date.isoformat() if region.first_trip_date else None,
                    'last_trip_date': region.last_trip_date.isoformat() if region.last_trip_date else None,
                    'bounding_box': {
                        'min_lat': region.min_lat,
                        'max_lat': region.max_lat,
                        'min_lon': region.min_lon,
                        'max_lon': region.max_lon
                    } if region.min_lat is not None else None
                })

            return result

        except Exception as e:
            logger.error(f"Error getting regions: {str(e)}")
            raise


    async def get_datasources_by_region(self) -> Dict[str, List[Dict[str, Any]]]:
        """
        Get all datasources grouped by region

        Returns:
            Dict[str, List[Dict[str, Any]]]: A dictionary containing the datasources grouped by region.
        """
        session = self.db
        try:
            datasources = session.query(DataSource).order_by(
                DataSource.region, DataSource.last_appearance.desc()
            ).all()

            result = {}
            for ds in datasources:
                if ds.region not in result:
                    result[ds.region] = []

                result[ds.region].append({
                    'name': ds.name,
                    'total_trips': ds.total_trips,
                    'first_appearance': ds.first_appearance.isoformat() if ds.first_appearance else None,
                    'last_appearance': ds.last_appearance.isoformat() if ds.last_appearance else None
                })

            return result

        except Exception as e:
            logger.error(f"Error getting datasources by region: {str(e)}")
            raise


    async def get_region_comparison(self) -> Dict[str, Any]:
        """
        Get comparison of the two most commonly appearing regions
        Returns which has the latest datasource

        Returns:
            Dict[str, Any]: A dictionary containing the comparison of the two most commonly appearing regions.
        """
        session = self.db
        try:
            # Get top 2 regions by trip count
            top_regions = session.query(
                Region.name,
                Region.total_trips
            ).order_by(
                Region.total_trips.desc()
            ).limit(2).all()

            if len(top_regions) < 2:
                return {
                    'error': 'Less than 2 regions available for comparison',
                    'available_regions': len(top_regions)
                }

            region1, region2 = top_regions[0].name, top_regions[1].name

            # Get latest datasource for each region
            latest_ds_query = text("""
            SELECT
                region,
                name as datasource,
                last_appearance
            FROM datasources d1
            WHERE last_appearance = (
                SELECT MAX(last_appearance)
                FROM datasources d2
                WHERE d2.region = d1.region
            )
            AND region IN (:region1, :region2)
            ORDER BY last_appearance DESC
            """)

            latest_datasources = session.execute(latest_ds_query, {
                'region1': region1,
                'region2': region2
            }).fetchall()

            result = {
                'top_regions': [
                    {'name': region1, 'total_trips': top_regions[0].total_trips},
                    {'name': region2, 'total_trips': top_regions[1].total_trips}
                ],
                'latest_datasources': []
            }

            for ds in latest_datasources:
                result['latest_datasources'].append({
                    'region': ds.region,
                    'datasource': ds.datasource,
                    'last_appearance': ds.last_appearance.isoformat()
                })

            # Determine which region has the latest datasource
            if latest_datasources:
                latest_region = latest_datasources[0].region
                result['region_with_latest_datasource'] = latest_region

            return result

        except Exception as e:
            logger.error(f"Error getting region comparison: {str(e)}")
            raise


    async def get_datasource_regions(self, datasource_name: str) -> List[str]:
        """
        Get all regions where a specific datasource has appeared

        Args:
            datasource_name (str): The name of the datasource.

        Returns:
            List[str]: A list of regions where the datasource has appeared.
        """
        session = self.db
        try:
            regions = session.query(DataSource.region).filter(
                DataSource.name == datasource_name
            ).distinct().all()

            return [region[0] for region in regions]

        except Exception as e:
            logger.error(f"Error getting regions for datasource {datasource_name}: {str(e)}")
            raise


    async def get_performance_metrics(self) -> Dict[str, Any]:
        """
        Get system performance metrics for scalability monitoring

        Returns:
            Dict[str, Any]: A dictionary containing the system performance metrics.
        """
        session = self.db
        try:
            # Get table sizes and index usage
            metrics_query = text("""
            SELECT
                (SELECT COUNT(*) FROM trips) as total_trips,
                (SELECT COUNT(*) FROM trip_groups) as total_trip_groups,
                (SELECT COUNT(*) FROM weekly_trip_summaries) as total_weekly_summaries,
                (SELECT COUNT(DISTINCT region) FROM trips) as total_regions,
                (SELECT COUNT(DISTINCT datasource) FROM trips) as total_datasources,
                (SELECT MAX(datetime) FROM trips) as latest_trip,
                (SELECT MIN(datetime) FROM trips) as earliest_trip
            """)

            result = session.execute(metrics_query).fetchone()

            return {
                'total_trips': result[0] or 0,
                'total_trip_groups': result[1] or 0,
                'total_weekly_summaries': result[2] or 0,
                'total_regions': result[3] or 0,
                'total_datasources': result[4] or 0,
                'latest_trip': result[5].isoformat() if result[5] else None,
                'earliest_trip': result[6].isoformat() if result[6] else None,
                'scalability_status': 'Good' if (result[0] or 0) < 100_000_000 else 'At capacity'
            }

        except Exception as e:
            logger.error(f"Error getting performance metrics: {str(e)}")
            raise
