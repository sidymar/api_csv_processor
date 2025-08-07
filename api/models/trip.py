
from sqlalchemy import Column, Integer, String, Float, DateTime, Index
from api.models.base import BaseModel

class Trip(BaseModel):
    """
    Individual trip record with optimized indexing for scalability

    Args:
        id (int): The ID of the trip.
        region (str): The region of the trip.
        origin_coord_lat (float): The latitude of the origin coordinate.
        origin_coord_lon (float): The longitude of the origin coordinate.
        destination_coord_lat (float): The latitude of the destination coordinate.
        destination_coord_lon (float): The longitude of the destination coordinate.
        datetime (datetime): The timestamp of the trip.
        datasource (str): The data source of the trip.
        hour_of_day (int): The hour of the day of the trip.
        day_of_week (int): The day of the week of the trip.
        week_number (int): The week number of the trip.
        year (int): The year of the trip.
        origin_geohash (str): The geohash of the origin coordinate.
        destination_geohash (str): The geohash of the destination coordinate.
    """
    __tablename__ = "trips"

    id = Column(Integer, primary_key=True, autoincrement=True)
    region = Column(String(100), nullable=False, index=True)
    origin_coord_lat = Column(Float, nullable=False)
    origin_coord_lon = Column(Float, nullable=False)
    destination_coord_lat = Column(Float, nullable=False)
    destination_coord_lon = Column(Float, nullable=False)
    datetime = Column(DateTime, nullable=False, index=True)
    datasource = Column(String(100), nullable=False, index=True)

    # Derived fields for optimization
    hour_of_day = Column(Integer, nullable=False, index=True)  # 0-23
    day_of_week = Column(Integer, nullable=False, index=True)  # 0-6
    week_number = Column(Integer, nullable=False, index=True)  # Week of year
    year = Column(Integer, nullable=False, index=True)

    # Spatial indexing helpers (for bounding box queries)
    origin_geohash = Column(String(20), index=True)
    destination_geohash = Column(String(20), index=True)

    # Composite indexes for common query patterns
    __table_args__ = (
        Index('idx_region_datetime', 'region', 'datetime'),
        Index('idx_origin_coords', 'origin_coord_lat', 'origin_coord_lon'),
        Index('idx_dest_coords', 'destination_coord_lat', 'destination_coord_lon'),
        Index('idx_time_grouping', 'hour_of_day', 'region'),
        Index('idx_weekly_analysis', 'region', 'year', 'week_number'),
        Index('idx_spatial_origin', 'origin_coord_lat', 'origin_coord_lon', 'region'),
        Index('idx_spatial_dest', 'destination_coord_lat', 'destination_coord_lon', 'region'),
    )