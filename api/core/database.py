from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool
from typing import Generator
import logging

from api.config import settings
from api.models.base import Base

logger = logging.getLogger(__name__)

# Database engine with connection pooling
engine = create_engine(
    settings.DATABASE_URL,
    poolclass=QueuePool,
    pool_size=20,
    max_overflow=40,
    pool_pre_ping=True,
    echo=settings.DEBUG
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

async def init_db():
    """Initialize database tables

    Raises:
        Exception: If there is an error initializing the database.
    """
    try:
        # Import all models to ensure they are registered
        from api.models.trip import Trip
        from api.models.ingestion_job import IngestionJob
        from api.models.analytics import TripGroup, WeeklyTripSummary, Region, DataSource

        # Create all tables
        Base.metadata.create_all(bind=engine)
        logger.info("Database tables created successfully")

    except Exception as e:
        logger.error(f"Error initializing database: {str(e)}")
        raise

def get_db() -> Generator[Session, None, None]:
    """
    Dependency to get database session
    Use with FastAPI Depends()

    Returns:
        Generator[Session, None, None]: A generator that yields a database session.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

class DatabaseManager:
    """Database manager for services that need direct access"""

    def __init__(self):
        self.engine = engine
        self.SessionLocal = SessionLocal

    def get_session(self) -> Session:
        """Get a database session"""
        return self.SessionLocal()

    def close_session(self, session: Session):
        """Close database session"""
        session.close()

# Global database manager instance
db_manager = DatabaseManager()