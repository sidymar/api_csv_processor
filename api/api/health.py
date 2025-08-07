from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime
from typing import Dict, Any

from api.core.database import get_db
from api.core.redis import get_redis, RedisManager

router = APIRouter()

@router.get("/")
async def health_check():
    """Basic health check

    Returns:
        Dict[str, Any]: A dictionary containing the health status, timestamp, and service name.
    """
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "service": "trips-data-pipeline"
    }

@router.get("/detailed")
async def detailed_health_check(
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis)
) -> Dict[str, Any]:
    """Detailed health check including dependencies

    Args:
        db (Session): The database session.
        redis_manager (RedisManager): The Redis manager.

    Returns:
        Dict[str, Any]: A dictionary containing the health status, timestamp, service name, and checks.
    """

    health_status = {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "service": "trips-data-pipeline",
        "checks": {}
    }

    # Database health check
    try:
        result = db.execute(text("SELECT 1")).fetchone()
        if result and result[0] == 1:
            health_status["checks"]["database"] = {
                "status": "healthy",
                "message": "Database connection successful"
            }
        else:
            health_status["checks"]["database"] = {
                "status": "unhealthy",
                "message": "Database query failed"
            }
            health_status["status"] = "unhealthy"
    except Exception as e:
        health_status["checks"]["database"] = {
            "status": "unhealthy",
            "message": f"Database connection failed: {str(e)}"
        }
        health_status["status"] = "unhealthy"

    # Redis health check
    try:
        if redis_manager.redis_client:
            await redis_manager.redis_client.ping()
            health_status["checks"]["redis"] = {
                "status": "healthy",
                "message": "Redis connection successful"
            }
        else:
            health_status["checks"]["redis"] = {
                "status": "unhealthy",
                "message": "Redis client not initialized"
            }
            health_status["status"] = "degraded"
    except Exception as e:
        health_status["checks"]["redis"] = {
            "status": "unhealthy",
            "message": f"Redis connection failed: {str(e)}"
        }
        health_status["status"] = "degraded"  # Redis failure doesn't break core functionality

    # Additional system checks
    try:
        # Check table existence
        tables_query = text("""
        SELECT table_name FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name IN ('trips', 'ingestion_jobs')
        """)
        tables = db.execute(tables_query).fetchall()

        if len(tables) >= 2:
            health_status["checks"]["database_tables"] = {
                "status": "healthy",
                "message": f"Found {len(tables)} required tables"
            }
        else:
            health_status["checks"]["database_tables"] = {
                "status": "unhealthy",
                "message": f"Missing required tables. Found: {len(tables)}"
            }
            health_status["status"] = "unhealthy"

    except Exception as e:
        health_status["checks"]["database_tables"] = {
            "status": "unhealthy",
            "message": f"Table check failed: {str(e)}"
        }
        health_status["status"] = "unhealthy"

    return health_status

@router.get("/metrics")
async def get_health_metrics(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Get system metrics for monitoring

    Args:
        db (Session): The database session.

    Returns:
        Dict[str, Any]: A dictionary containing the timestamp, metrics, and metrics data.
    """

    try:
        # Get basic database metrics
        metrics_query = text("""
        SELECT
            (SELECT COUNT(*) FROM trips) as total_trips,
            (SELECT COUNT(*) FROM ingestion_jobs) as total_jobs,
            (SELECT COUNT(*) FROM ingestion_jobs WHERE status = 'processing') as active_jobs,
            (SELECT MAX(created_at) FROM trips) as latest_trip_date
        """)

        result = db.execute(metrics_query).fetchone()

        return {
            "timestamp": datetime.utcnow().isoformat(),
            "metrics": {
                "total_trips": result[0] or 0,
                "total_jobs": result[1] or 0,
                "active_jobs": result[2] or 0,
                "latest_trip_date": result[3].isoformat() if result[3] else None
            }
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get metrics: {str(e)}")