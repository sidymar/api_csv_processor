from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, validator
from sqlalchemy.orm import Session
from typing import Optional, List, Dict, Any

from api.core.database import get_db
from api.core.redis import get_redis, RedisManager
from api.core.security import verify_api_key
from api.services.analytics_service import AnalyticsService
from api.config import settings

router = APIRouter()

# Pydantic models
class BoundingBox(BaseModel):
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float

    @validator('min_lat', 'max_lat')
    def validate_latitude(cls, v):
        if not -90 <= v <= 90:
            raise ValueError('Latitude must be between -90 and 90')
        return v

    @validator('min_lon', 'max_lon')
    def validate_longitude(cls, v):
        if not -180 <= v <= 180:
            raise ValueError('Longitude must be between -180 and 180')
        return v

    @validator('max_lat')
    def validate_lat_order(cls, v, values):
        if 'min_lat' in values and v <= values['min_lat']:
            raise ValueError('max_lat must be greater than min_lat')
        return v

    @validator('max_lon')
    def validate_lon_order(cls, v, values):
        if 'min_lon' in values and v <= values['min_lon']:
            raise ValueError('max_lon must be greater than min_lon')
        return v

class WeeklyTripsRequest(BaseModel):
    bounding_box: Optional[BoundingBox] = None
    region: Optional[str] = None

    @validator('region')
    def validate_region(cls, v):
        if v is not None:
            if len(v.strip()) == 0:
                raise ValueError('Region cannot be empty')
            if len(v) > settings.MAX_REGION_LENGTH:
                raise ValueError(f'Region name too long (max {settings.MAX_REGION_LENGTH} characters)')
            # Basic sanitization
            if any(char in v for char in ['<', '>', '"', "'", '&']):
                raise ValueError('Region name contains invalid characters')
        return v.strip() if v else v

class WeeklyTripsResponse(BaseModel):
    area_type: str
    area_identifier: str
    weekly_average: float
    total_trips: int
    weeks_analyzed: int

class TripGroupResponse(BaseModel):
    id: int
    region: str
    origin_area: Dict[str, float]
    destination_area: Dict[str, float]
    time_period: str
    trip_count: int
    first_seen: Optional[str]
    last_updated: Optional[str]

@router.post("/weekly-trips", response_model=WeeklyTripsResponse)
async def get_weekly_average_trips(
    request: WeeklyTripsRequest,
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
):
    """
    Get weekly average number of trips for a specific area
    Area can be defined by bounding box coordinates or region name

    Requires authentication.
    """

    if not request.bounding_box and not request.region:
        raise HTTPException(status_code=400, detail="Either bounding_box or region must be provided")

    try:
        analytics_service = AnalyticsService(db, redis_manager)

        if request.bounding_box:
            result = await analytics_service.get_weekly_average_by_bounding_box(
                request.bounding_box.min_lat,
                request.bounding_box.max_lat,
                request.bounding_box.min_lon,
                request.bounding_box.max_lon
            )
            area_type = "bounding_box"
            area_identifier = f"({request.bounding_box.min_lat},{request.bounding_box.min_lon})-({request.bounding_box.max_lat},{request.bounding_box.max_lon})"
        else:
            result = await analytics_service.get_weekly_average_by_region(request.region)
            area_type = "region"
            area_identifier = request.region

        return WeeklyTripsResponse(
            area_type=area_type,
            area_identifier=area_identifier,
            weekly_average=result['weekly_average'],
            total_trips=result['total_trips'],
            weeks_analyzed=result['weeks_analyzed']
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error calculating weekly trips: {str(e)}")

@router.get("/trip-groups")
async def get_trip_groups(
    limit: int = 100,
    offset: int = 0,
    min_trip_count: int = 1,
    region: Optional[str] = None,
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, Any]:
    """Get grouped trips with similar origin, destination, and time of day"""

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        groups = await analytics_service.get_trip_groups(limit, offset, min_trip_count, region)

        return {
            "groups": groups,
            "limit": limit,
            "offset": offset,
            "min_trip_count": min_trip_count,
            "region_filter": region
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting trip groups: {str(e)}")

@router.get("/regions")
async def get_regions(
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, List[Dict[str, Any]]]:
    """Get all available regions with statistics"""

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        regions = await analytics_service.get_all_regions()

        return {"regions": regions}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting regions: {str(e)}")

@router.get("/datasources")
async def get_datasources(
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, Any]:
    """Get all available datasources and their regions"""

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        datasources = await analytics_service.get_datasources_by_region()

        return {"datasources": datasources}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting datasources: {str(e)}")

@router.get("/region-comparison")
async def get_region_comparison(
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, Any]:
    """
    Get comparison of the two most commonly appearing regions
    Returns which has the latest datasource (Bonus Question 1)
    """

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        comparison = await analytics_service.get_region_comparison()

        return comparison

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting region comparison: {str(e)}")

@router.get("/datasource-regions/{datasource_name}")
async def get_datasource_regions(
    datasource_name: str,
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, List[str]]:
    """
    Get all regions where a specific datasource has appeared
    (Bonus Question 2: What regions has the "cheap_mobile" datasource appeared in?)
    """

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        regions = await analytics_service.get_datasource_regions(datasource_name)

        return {
            "datasource": datasource_name,
            "regions": regions
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting regions for datasource {datasource_name}: {str(e)}")

@router.get("/performance-metrics")
async def get_performance_metrics(
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, Any]:
    """Get system performance metrics for scalability monitoring"""

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        metrics = await analytics_service.get_performance_metrics()

        return metrics

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting performance metrics: {str(e)}")

@router.get("/time-distribution/{region}")
async def get_time_distribution(
    region: str,
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, Any]:
    """Get trip distribution by time of day for a specific region"""

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        distribution = await analytics_service.get_time_distribution(region)

        return {
            "region": region,
            "time_distribution": distribution
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting time distribution for region {region}: {str(e)}")

@router.get("/popular-routes")
async def get_popular_routes(
    region: Optional[str] = None,
    limit: int = 20,
    min_trips: int = 10,
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, Any]:
    """Get most popular routes (origin-destination pairs)"""

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        routes = await analytics_service.get_popular_routes(region, limit, min_trips)

        return {
            "region_filter": region,
            "routes": routes,
            "limit": limit,
            "min_trips": min_trips
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting popular routes: {str(e)}")

@router.get("/weekly-growth/{region}")
async def get_weekly_growth(
    region: str,
    weeks_back: int = 12,
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
) -> Dict[str, Any]:
    """Get weekly growth analysis for a region"""

    try:
        analytics_service = AnalyticsService(db, redis_manager)
        growth_data = await analytics_service.get_weekly_growth(region, weeks_back)

        return {
            "region": region,
            "weeks_analyzed": weeks_back,
            "growth_data": growth_data
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting weekly growth for region {region}: {str(e)}")