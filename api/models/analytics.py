from sqlalchemy import Column, Integer, String, Float, DateTime, Index
from api.models.base import BaseModel

class TripGroup(BaseModel):
    """
    Pre-aggregated trip groups for similar trips (origin, destination, time of day)
    This table provides O(1) access to grouped data for scalability

    Args:
        id (int): The ID of the trip group.
        region (str): The region of the trip group.
        origin_lat_rounded (float): The rounded latitude of the origin.
        origin_lon_rounded (float): The rounded longitude of the origin.
        dest_lat_rounded (float): The rounded latitude of the destination.
        dest_lon_rounded (float): The rounded longitude of the destination.
        hour_group (int): The hour group of the trip.
        trip_count (int): The number of trips in the group.
        avg_trip_duration (float): The average trip duration in the group.
        first_seen (datetime): The first seen date of the trip group.
    """

    __tablename__ = "trip_groups"

    id = Column(Integer, primary_key=True, autoincrement=True)
    region = Column(String(100), nullable=False, index=True)

    # Origin area (rounded coordinates for grouping)
    origin_lat_rounded = Column(Float, nullable=False)  # Rounded to ~100m precision
    origin_lon_rounded = Column(Float, nullable=False)

    # Destination area (rounded coordinates for grouping)
    dest_lat_rounded = Column(Float, nullable=False)
    dest_lon_rounded = Column(Float, nullable=False)

    # Time grouping
    hour_group = Column(Integer, nullable=False)  # Hour ranges: 0-5, 6-11, 12-17, 18-23

    # Aggregated data
    trip_count = Column(Integer, nullable=False, default=0)
    avg_trip_duration = Column(Float)  # If duration data becomes available

    # Metadata
    first_seen = Column(DateTime, nullable=False)

    __table_args__ = (
        Index('idx_trip_group_lookup', 'region', 'origin_lat_rounded', 'origin_lon_rounded',
              'dest_lat_rounded', 'dest_lon_rounded', 'hour_group', unique=True),
        Index('idx_trip_count', 'trip_count'),
    )

class WeeklyTripSummary(BaseModel):
    """Pre-computed weekly trip summaries for fast analytics
    This materialized view approach provides O(1) weekly analytics

    Args:
        id (int): The ID of the weekly trip summary.
        region (str): The region of the weekly trip summary.
        year (int): The year of the weekly trip summary.
        week_number (int): The week number of the weekly trip summary.
        total_trips (int): The total number of trips in the weekly summary.
        unique_origins (int): The number of unique origins in the weekly summary.
        unique_destinations (int): The number of unique destinations in the weekly summary.
        morning_trips (int): The number of trips in the morning.
        afternoon_trips (int): The number of trips in the afternoon.
        evening_trips (int): The number of trips in the evening.
        night_trips (int): The number of trips in the night.
        min_lat (float): The minimum latitude of the region.
        max_lat (float): The maximum latitude of the region.
        min_lon (float): The minimum longitude of the region.
        max_lon (float): The maximum longitude of the region.
    """

    __tablename__ = "weekly_trip_summaries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    region = Column(String(100), nullable=False, index=True)
    year = Column(Integer, nullable=False)
    week_number = Column(Integer, nullable=False)  # 1-53

    # Trip counts
    total_trips = Column(Integer, nullable=False, default=0)
    unique_origins = Column(Integer, default=0)
    unique_destinations = Column(Integer, default=0)

    # Time distribution
    morning_trips = Column(Integer, default=0)    # 6-11
    afternoon_trips = Column(Integer, default=0)  # 12-17
    evening_trips = Column(Integer, default=0)    # 18-23
    night_trips = Column(Integer, default=0)      # 0-5

    # Geographic spread
    min_lat = Column(Float)
    max_lat = Column(Float)
    min_lon = Column(Float)
    max_lon = Column(Float)

    __table_args__ = (
        Index('idx_weekly_summary', 'region', 'year', 'week_number', unique=True),
        Index('idx_weekly_lookup', 'region', 'year', 'week_number'),
    )

class Region(BaseModel):
    """
    Region definitions and metadata

    Args:
        id (int): The ID of the region.
        name (str): The name of the region.
        min_lat (float): The minimum latitude of the region.
        max_lat (float): The maximum latitude of the region.
        min_lon (float): The minimum longitude of the region.
        max_lon (float): The maximum longitude of the region.
        total_trips (int): The total number of trips in the region.
        first_trip_date (datetime): The first trip date in the region.
        last_trip_date (datetime): The last trip date in the region.
    """
    __tablename__ = "regions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True, index=True)

    # Bounding box for the region (if available)
    min_lat = Column(Float)
    max_lat = Column(Float)
    min_lon = Column(Float)
    max_lon = Column(Float)

    # Statistics
    total_trips = Column(Integer, default=0)
    first_trip_date = Column(DateTime)
    last_trip_date = Column(DateTime)

class DataSource(BaseModel):
    """
    Track data sources and their appearance in regions

    Args:
        id (int): The ID of the data source.
        name (str): The name of the data source.
        region (str): The region of the data source.
        total_trips (int): The total number of trips in the data source.
        first_appearance (datetime): The first appearance of the data source.
        last_appearance (datetime): The last appearance of the data source.
    """
    __tablename__ = "datasources"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False, index=True)
    region = Column(String(100), nullable=False, index=True)

    # Statistics
    total_trips = Column(Integer, default=0)
    first_appearance = Column(DateTime, nullable=False)
    last_appearance = Column(DateTime, nullable=False)

    __table_args__ = (
        Index('idx_datasource_region', 'name', 'region', unique=True),
        Index('idx_latest_datasource', 'region', 'last_appearance'),
    )