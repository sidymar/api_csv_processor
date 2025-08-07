
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from api.api.health import router as health_router
from api.api.ingestion import router as ingestion_router
from api.api.analytics import router as analytics_router
from api.core.database import init_db
from api.core.redis import init_redis
from api.config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan for the application

    Args:
        app (FastAPI): The FastAPI application.
    """

    # Startup
    logger.info("Starting Data Engineering Pipeline API")
    await init_db()
    await init_redis()
    yield
    # Shutdown
    logger.info("Shutting down Data Engineering Pipeline API")

app = FastAPI(
    title="Vehicle Trips Data Engineering Pipeline",
    description="Scalable pipeline for ingesting and analyzing vehicle trip data",
    version="1.0.0",
    lifespan=lifespan
)

# CORS middleware - More secure configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.get_cors_origins_list(),
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=settings.CORS_ALLOW_METHODS,
    allow_headers=settings.CORS_ALLOW_HEADERS,
)

# Include routers
app.include_router(health_router, prefix="/health", tags=["health"])
app.include_router(ingestion_router, prefix="/ingest", tags=["ingestion"])
app.include_router(analytics_router, prefix="/analytics", tags=["analytics"])

@app.get("/")
async def root():
    """Root endpoint

    Returns:
        Dict[str, str]: The root endpoint response.
    """

    return {
        "message": "Vehicle Trips Data Engineering Pipeline",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        workers=settings.MAX_WORKERS,
        reload=settings.DEBUG
    )