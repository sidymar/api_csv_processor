import pytest
import asyncio

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from unittest.mock import AsyncMock

from api.main import app
from api.core.database import get_db, Base
from api.core.redis import get_redis, RedisManager


# Test database URL (use SQLite for testing)
TEST_DATABASE_URL = "sqlite:///./test_trips.db"

# Create test engine
test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False}  # SQLite specific
)

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session.

    Returns:
        asyncio.AbstractEventLoop: The event loop.
    """

    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="function")
def db_session():
    """Create a fresh database for each test

    Returns:
        Session: The database session.
    """
    # Create all tables
    Base.metadata.create_all(bind=test_engine)

    # Create session
    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()
        # Drop all tables after test
        Base.metadata.drop_all(bind=test_engine)

@pytest.fixture(scope="function")
def mock_redis():
    """Mock Redis for testing

    Returns:
        AsyncMock: The mock Redis manager.
    """
    mock_redis = AsyncMock(spec=RedisManager)
    mock_redis.redis_client = AsyncMock()

    # Mock common Redis operations
    mock_redis.set_job_status = AsyncMock()
    mock_redis.get_job_status = AsyncMock(return_value=None)
    mock_redis.publish_job_update = AsyncMock()
    mock_redis.cache_analytics_result = AsyncMock()
    mock_redis.get_cached_analytics_result = AsyncMock(return_value=None)
    mock_redis.subscribe_to_job_updates = AsyncMock()

    return mock_redis

@pytest.fixture(scope="function")
def client(db_session, mock_redis):
    """Create test client with overridden dependencies

    Args:
        db_session (Session): The database session.
        mock_redis (AsyncMock): The mock Redis manager.
    """

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    def override_get_redis():
        return mock_redis

    # Override dependencies
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis

    with TestClient(app) as client:
        yield client

    # Clean up overrides
    app.dependency_overrides.clear()

@pytest.fixture
def sample_trip_data():
    """Sample trip data for testing

    Returns:
        Dict[str, Any]: The sample trip data.
    """
    return {
        "region": "Prague",
        "origin_coord": "POINT (50.0755 14.4378)",
        "destination_coord": "POINT (50.0596 14.4656)",
        "datetime": "2024-01-15T10:30:00",
        "datasource": "test_source"
    }

@pytest.fixture
def sample_csv_content():
    """Sample CSV content for upload testing

    Returns:
        bytes: The sample CSV content.
    """
    csv_content = """region,origin_coord,destination_coord,datetime,datasource
Prague,POINT (50.0755 14.4378),POINT (50.0596 14.4656),2024-01-15T10:30:00,mobile_app
Turin,POINT (45.0703 7.6869),POINT (45.0599 7.6797),2024-01-15T14:22:00,cheap_mobile
Hamburg,POINT (53.5511 9.9937),POINT (53.5503 10.0006),2024-01-15T16:45:00,hvv_transport
"""
    return csv_content.encode('utf-8')

@pytest.fixture
def sample_regions(db_session):
    """Create sample regions in database

    Args:
        db_session (Session): The database session.

    Returns:
        List[Region]: The sample regions.
    """
    from api.models.analytics import Region

    regions = [
        Region(
            name="Prague",
            min_lat=49.9,
            max_lat=50.2,
            min_lon=14.0,
            max_lon=14.8,
            total_trips=100
        ),
        Region(
            name="Turin",
            min_lat=44.9,
            max_lat=45.2,
            min_lon=7.4,
            max_lon=7.9,
            total_trips=75
        )
    ]

    db_session.add_all(regions)
    db_session.commit()

    return regions

@pytest.fixture
def sample_trips(db_session, sample_regions):
    """Create sample trips in database

    Args:
        db_session (Session): The database session.
        sample_regions (List[Region]): The sample regions.

    Returns:
        List[Trip]: The sample trips.
    """
    from api.models.trip import Trip
    from datetime import datetime

    trips = [
        Trip(
            region="Prague",
            origin_coord_lat=50.0755,
            origin_coord_lon=14.4378,
            destination_coord_lat=50.0596,
            destination_coord_lon=14.4656,
            datetime=datetime(2024, 1, 15, 10, 30),
            datasource="mobile_app",
            hour_of_day=10,
            day_of_week=0,  # Monday
            week_number=3,
            year=2024,
            origin_geohash="u2ryku6p",
            destination_geohash="u2ryku6q"
        ),
        Trip(
            region="Prague",
            origin_coord_lat=50.0800,
            origin_coord_lon=14.4400,
            destination_coord_lat=50.0650,
            destination_coord_lon=14.4700,
            datetime=datetime(2024, 1, 15, 15, 45),
            datasource="taxi_app",
            hour_of_day=15,
            day_of_week=0,
            week_number=3,
            year=2024,
            origin_geohash="u2ryku6r",
            destination_geohash="u2ryku6s"
        ),
        Trip(
            region="Turin",
            origin_coord_lat=45.0703,
            origin_coord_lon=7.6869,
            destination_coord_lat=45.0599,
            destination_coord_lon=7.6797,
            datetime=datetime(2024, 1, 15, 14, 22),
            datasource="cheap_mobile",
            hour_of_day=14,
            day_of_week=0,
            week_number=3,
            year=2024,
            origin_geohash="u0nd9h4p",
            destination_geohash="u0nd9h4q"
        )
    ]

    db_session.add_all(trips)
    db_session.commit()

    return trips

@pytest.fixture
def sample_weekly_summaries(db_session):
    """Create sample weekly summaries

    Args:
        db_session (Session): The database session.

    Returns:
        List[WeeklyTripSummary]: The sample weekly summaries.
    """
    from api.models.analytics import WeeklyTripSummary

    summaries = [
        WeeklyTripSummary(
            region="Prague",
            year=2024,
            week_number=1,
            total_trips=50,
            morning_trips=15,
            afternoon_trips=20,
            evening_trips=10,
            night_trips=5
        ),
        WeeklyTripSummary(
            region="Prague",
            year=2024,
            week_number=2,
            total_trips=60,
            morning_trips=18,
            afternoon_trips=25,
            evening_trips=12,
            night_trips=5
        ),
        WeeklyTripSummary(
            region="Turin",
            year=2024,
            week_number=1,
            total_trips=30,
            morning_trips=8,
            afternoon_trips=12,
            evening_trips=7,
            night_trips=3
        )
    ]

    db_session.add_all(summaries)
    db_session.commit()

    return summaries

@pytest.fixture
def sample_datasources(db_session):
    """Create sample datasources

    Args:
        db_session (Session): The database session.

    Returns:
        List[DataSource]: The sample datasources.
    """
    from api.models.analytics import DataSource
    from datetime import datetime

    datasources = [
        DataSource(
            name="cheap_mobile",
            region="Prague",
            total_trips=50,
            first_appearance=datetime(2024, 1, 1),
            last_appearance=datetime(2024, 1, 15)
        ),
        DataSource(
            name="cheap_mobile",
            region="Turin",
            total_trips=30,
            first_appearance=datetime(2024, 1, 5),
            last_appearance=datetime(2024, 1, 10)
        ),
        DataSource(
            name="premium_taxi",
            region="Prague",
            total_trips=40,
            first_appearance=datetime(2024, 1, 3),
            last_appearance=datetime(2024, 1, 20)
        )
    ]

    db_session.add_all(datasources)
    db_session.commit()

    return datasources

@pytest.fixture
def sample_ingestion_job(db_session):
    """Create sample ingestion job

    Args:
        db_session (Session): The database session.

    Returns:
        IngestionJob: The sample ingestion job.
    """
    from api.models.ingestion_job import IngestionJob
    from datetime import datetime

    job = IngestionJob(
        id="test-job-123",
        filename="test_data.csv",
        status="completed",
        total_rows=100,
        processed_rows=100,
        successful_rows=98,
        failed_rows=2,
        started_at=datetime(2024, 1, 15, 10, 0),
        completed_at=datetime(2024, 1, 15, 10, 5),
        chunk_size=10000
    )

    db_session.add(job)
    db_session.commit()

    return job

# Helper functions for tests
@pytest.fixture
def assert_trip_data():
    """Helper function to assert trip data

    Returns:
        Callable: The helper function.
    """

    def _assert_trip_data(trip_dict, expected_region="Prague"):
        assert trip_dict["region"] == expected_region
        assert "origin_coord_lat" in trip_dict
        assert "origin_coord_lon" in trip_dict
        assert "destination_coord_lat" in trip_dict
        assert "destination_coord_lon" in trip_dict
        assert "datetime" in trip_dict
        assert "datasource" in trip_dict

    return _assert_trip_data

@pytest.fixture
def create_test_file():
    """Helper to create test files

    Returns:
        Callable: The helper function.
    """

    import tempfile
    import os

    created_files = []

    def _create_file(content: bytes, filename: str = "test.csv"):
        temp_file = tempfile.NamedTemporaryFile(
            mode='wb',
            suffix=f"_{filename}",
            delete=False
        )
        temp_file.write(content)
        temp_file.close()
        created_files.append(temp_file.name)
        return temp_file.name

    yield _create_file

    # Cleanup created files
    for file_path in created_files:
        if os.path.exists(file_path):
            os.unlink(file_path)