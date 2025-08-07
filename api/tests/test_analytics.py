import pytest
from unittest.mock import patch, AsyncMock

from api.config import settings

class TestAnalyticsAPI:
    """Test cases for analytics endpoints

    Args:
        client (TestClient): The test client.
        sample_weekly_summaries (List[WeeklyTripSummary]): The sample weekly summaries.
        mock_redis (AsyncMock): The mock Redis manager.
    """

    def test_weekly_trips_by_region(self, client, sample_weekly_summaries, mock_redis):
        """Test getting weekly trip averages by region

        Args:
            client (TestClient): The test client.
            sample_weekly_summaries (List[WeeklyTripSummary]): The sample weekly summaries.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        # Mock the analytics service
        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_service.return_value.get_weekly_average_by_region = AsyncMock(
                return_value={
                    'weekly_average': 55.0,
                    'total_trips': 110,
                    'weeks_analyzed': 2
                }
            )

            response = client.post(
                "/analytics/weekly-trips",
                json={"region": "Prague"},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

        assert response.status_code == 200
        data = response.json()

        assert data["area_type"] == "region"
        assert data["area_identifier"] == "Prague"
        assert data["weekly_average"] == 55.0
        assert data["total_trips"] == 110
        assert data["weeks_analyzed"] == 2

    def test_weekly_trips_by_bounding_box(self, client, mock_redis):
        """Test getting weekly trip averages by bounding box

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_service.return_value.get_weekly_average_by_bounding_box = AsyncMock(
                return_value={
                    'weekly_average': 75.5,
                    'total_trips': 151,
                    'weeks_analyzed': 2
                }
            )

            response = client.post(
                "/analytics/weekly-trips",
                json={
                    "bounding_box": {
                        "min_lat": 49.9,
                        "max_lat": 50.2,
                        "min_lon": 14.0,
                        "max_lon": 14.8
                    }
                },
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

        assert response.status_code == 200
        data = response.json()

        assert data["area_type"] == "bounding_box"
        assert data["weekly_average"] == 75.5
        assert "(49.9,14.0)-(50.2,14.8)" in data["area_identifier"]

    def test_weekly_trips_missing_parameters(self, client):
        """Test weekly trips endpoint with missing parameters

        Args:
            client (TestClient): The test client.
        """

        response = client.post(
            "/analytics/weekly-trips",
            json={},  # No region or bounding_box
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 400
        assert "Either bounding_box or region must be provided" in response.json()["detail"]

    def test_get_trip_groups(self, client, mock_redis):
        """Test getting trip groups

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_groups = [
                {
                    'id': 1,
                    'region': 'Prague',
                    'origin_area': {'lat': 50.075, 'lon': 14.438},
                    'destination_area': {'lat': 50.060, 'lon': 14.466},
                    'time_period': 'Morning (6-11)',
                    'trip_count': 25,
                    'first_seen': '2024-01-15T10:30:00',
                    'last_updated': '2024-01-15T15:00:00'
                }
            ]

            mock_service.return_value.get_trip_groups = AsyncMock(return_value=mock_groups)

            response = client.get(
            "/analytics/trip-groups?limit=50&min_trip_count=10",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert "groups" in data
        assert len(data["groups"]) == 1
        assert data["groups"][0]["region"] == "Prague"
        assert data["groups"][0]["trip_count"] == 25
        assert data["limit"] == 50
        assert data["min_trip_count"] == 10

    def test_get_regions(self, client, sample_regions, mock_redis):
        """Test getting all regions

        Args:
            client (TestClient): The test client.
            sample_regions (List[Region]): The sample regions.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_regions = [
                {
                    'name': 'Prague',
                    'total_trips': 100,
                    'first_trip_date': '2024-01-01T00:00:00',
                    'last_trip_date': '2024-01-15T23:59:59',
                    'bounding_box': {
                        'min_lat': 49.9,
                        'max_lat': 50.2,
                        'min_lon': 14.0,
                        'max_lon': 14.8
                    }
                },
                {
                    'name': 'Turin',
                    'total_trips': 75,
                    'first_trip_date': '2024-01-05T00:00:00',
                    'last_trip_date': '2024-01-15T20:00:00',
                    'bounding_box': {
                        'min_lat': 44.9,
                        'max_lat': 45.2,
                        'min_lon': 7.4,
                        'max_lon': 7.9
                    }
                }
            ]

            mock_service.return_value.get_all_regions = AsyncMock(return_value=mock_regions)

            response = client.get(
            "/analytics/regions",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert "regions" in data
        assert len(data["regions"]) == 2
        assert data["regions"][0]["name"] == "Prague"
        assert data["regions"][1]["name"] == "Turin"

    def test_get_datasources(self, client, mock_redis):
        """Test getting all datasources

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_datasources = {
                'Prague': [
                    {
                        'name': 'cheap_mobile',
                        'total_trips': 50,
                        'first_appearance': '2024-01-01T00:00:00',
                        'last_appearance': '2024-01-15T23:59:59'
                    },
                    {
                        'name': 'premium_taxi',
                        'total_trips': 40,
                        'first_appearance': '2024-01-03T00:00:00',
                        'last_appearance': '2024-01-20T12:00:00'
                    }
                ],
                'Turin': [
                    {
                        'name': 'cheap_mobile',
                        'total_trips': 30,
                        'first_appearance': '2024-01-05T00:00:00',
                        'last_appearance': '2024-01-10T18:30:00'
                    }
                ]
            }

            mock_service.return_value.get_datasources_by_region = AsyncMock(return_value=mock_datasources)

            response = client.get(
            "/analytics/datasources",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert "datasources" in data
        assert "Prague" in data["datasources"]
        assert "Turin" in data["datasources"]
        assert len(data["datasources"]["Prague"]) == 2
        assert len(data["datasources"]["Turin"]) == 1

    def test_region_comparison(self, client, mock_redis):
        """Test region comparison (Bonus Question 1)

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_comparison = {
                'top_regions': [
                    {'name': 'Prague', 'total_trips': 100},
                    {'name': 'Turin', 'total_trips': 75}
                ],
                'latest_datasources': [
                    {
                        'region': 'Prague',
                        'datasource': 'premium_taxi',
                        'last_appearance': '2024-01-20T12:00:00'
                    },
                    {
                        'region': 'Turin',
                        'datasource': 'cheap_mobile',
                        'last_appearance': '2024-01-10T18:30:00'
                    }
                ],
                'region_with_latest_datasource': 'Prague'
            }

            mock_service.return_value.get_region_comparison = AsyncMock(return_value=mock_comparison)

            response = client.get(
            "/analytics/region-comparison",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert "top_regions" in data
        assert "latest_datasources" in data
        assert "region_with_latest_datasource" in data
        assert data["region_with_latest_datasource"] == "Prague"
        assert len(data["top_regions"]) == 2

    def test_datasource_regions(self, client, mock_redis):
        """Test getting regions for specific datasource (Bonus Question 2)

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_regions = ['Prague', 'Turin', 'Hamburg', 'Vienna']

            mock_service.return_value.get_datasource_regions = AsyncMock(return_value=mock_regions)

            response = client.get(
            "/analytics/datasource-regions/cheap_mobile",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert data["datasource"] == "cheap_mobile"
        assert "regions" in data
        assert len(data["regions"]) == 4
        assert "Prague" in data["regions"]
        assert "Turin" in data["regions"]

    def test_performance_metrics(self, client, mock_redis):
        """Test getting performance metrics

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_metrics = {
                'total_trips': 2500,
                'total_trip_groups': 150,
                'total_weekly_summaries': 25,
                'total_regions': 5,
                'total_datasources': 8,
                'latest_trip': '2024-01-15T23:59:59',
                'earliest_trip': '2024-01-01T00:00:00',
                'scalability_status': 'Good'
            }

            mock_service.return_value.get_performance_metrics = AsyncMock(return_value=mock_metrics)

            response = client.get(
            "/analytics/performance-metrics",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert data["total_trips"] == 2500
        assert data["scalability_status"] == "Good"
        assert "latest_trip" in data
        assert "earliest_trip" in data

    def test_time_distribution(self, client, mock_redis):
        """Test getting time distribution for a region

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_distribution = {
                'night_trips': 50,
                'morning_trips': 200,
                'afternoon_trips': 300,
                'evening_trips': 150
            }

            mock_service.return_value.get_time_distribution = AsyncMock(return_value=mock_distribution)

            response = client.get(
            "/analytics/time-distribution/Prague",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert data["region"] == "Prague"
        assert "time_distribution" in data
        assert data["time_distribution"]["morning_trips"] == 200
        assert data["time_distribution"]["afternoon_trips"] == 300

    def test_popular_routes(self, client, mock_redis):
        """Test getting popular routes

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_routes = [
                {
                    'region': 'Prague',
                    'origin': {'lat': 50.075, 'lon': 14.438},
                    'destination': {'lat': 50.060, 'lon': 14.466},
                    'trip_count': 125,
                    'datasource_count': 3,
                    'first_trip': '2024-01-01T08:00:00',
                    'last_trip': '2024-01-15T18:30:00'
                }
            ]

            mock_service.return_value.get_popular_routes = AsyncMock(return_value=mock_routes)

            response = client.get(
            "/analytics/popular-routes?region=Prague&limit=10&min_trips=50",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert "routes" in data
        assert data["region_filter"] == "Prague"
        assert data["limit"] == 10
        assert data["min_trips"] == 50
        assert len(data["routes"]) == 1
        assert data["routes"][0]["trip_count"] == 125

    def test_weekly_growth(self, client, mock_redis):
        """Test getting weekly growth analysis

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_growth_data = [
                {
                    'year': 2024,
                    'week_number': 3,
                    'total_trips': 120,
                    'prev_week_trips': 100,
                    'growth_percentage': 20.0
                },
                {
                    'year': 2024,
                    'week_number': 2,
                    'total_trips': 100,
                    'prev_week_trips': 90,
                    'growth_percentage': 11.11
                }
            ]

            mock_service.return_value.get_weekly_growth = AsyncMock(return_value=mock_growth_data)

            response = client.get(
            "/analytics/weekly-growth/Prague?weeks_back=12",
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        assert response.status_code == 200
        data = response.json()

        assert data["region"] == "Prague"
        assert data["weeks_analyzed"] == 12
        assert "growth_data" in data
        assert len(data["growth_data"]) == 2
        assert data["growth_data"][0]["growth_percentage"] == 20.0


class TestAnalyticsService:
    """Test cases for the AnalyticsService

    Args:
        db_session (Session): The database session.
        mock_redis (AsyncMock): The mock Redis manager.
    """

    @pytest.mark.asyncio
    async def test_weekly_average_by_region_with_cache(self, db_session, mock_redis, sample_weekly_summaries):
        """Test weekly average calculation with caching"""
        from api.services.analytics_service import AnalyticsService

        # Mock cache miss, then hit
        mock_redis.get_cached_analytics_result.side_effect = [None, {'weekly_average': 55.0}]

        service = AnalyticsService(db_session, mock_redis)

        # First call should hit database
        result1 = await service.get_weekly_average_by_region("Prague")
        assert result1['weekly_average'] == 55.0

        # Verify cache was called
        mock_redis.cache_analytics_result.assert_called_once()

        # Second call should hit cache
        result2 = await service.get_weekly_average_by_region("Prague")
        assert result2['weekly_average'] == 55.0

    @pytest.mark.asyncio
    async def test_bounding_box_query(self, db_session, mock_redis, sample_trips):
        """Test bounding box query functionality
        """
        from api.services.analytics_service import AnalyticsService

        mock_redis.get_cached_analytics_result.return_value = None

        service = AnalyticsService(db_session, mock_redis)

        # Query Prague area
        result = await service.get_weekly_average_by_bounding_box(
            min_lat=49.9,
            max_lat=50.2,
            min_lon=14.0,
            max_lon=14.8
        )

        assert result['total_trips'] > 0
        assert result['weeks_analyzed'] > 0
        assert isinstance(result['weekly_average'], float)

    @pytest.mark.asyncio
    async def test_region_comparison_logic(self, db_session, mock_redis, sample_datasources):
        """Test region comparison logic for bonus question 1

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
            sample_datasources (List[DataSource]): The sample datasources.
        """
        from api.services.analytics_service import AnalyticsService

        mock_redis.get_cached_analytics_result.return_value = None

        service = AnalyticsService(db_session, mock_redis)

        result = await service.get_region_comparison()

        assert 'top_regions' in result
        assert 'latest_datasources' in result
        assert len(result['top_regions']) <= 2

        if 'region_with_latest_datasource' in result:
            assert result['region_with_latest_datasource'] in ['Prague', 'Turin']

    @pytest.mark.asyncio
    async def test_datasource_regions_query(self, db_session, mock_redis, sample_datasources):
        """Test getting regions for specific datasource

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
            sample_datasources (List[DataSource]): The sample datasources.
        """
        from api.services.analytics_service import AnalyticsService

        mock_redis.get_cached_analytics_result.return_value = None

        service = AnalyticsService(db_session, mock_redis)

        regions = await service.get_datasource_regions("cheap_mobile")

        assert isinstance(regions, list)
        assert "Prague" in regions
        assert "Turin" in regions


class TestAnalyticsValidation:
    """Test analytics input validation

    Args:
        client (TestClient): The test client.
    """

    def test_invalid_bounding_box(self, client):
        """Test invalid bounding box coordinates
        """

        response = client.post(
            "/analytics/weekly-trips",
            json={
                "bounding_box": {
                    "min_lat": 50.2,  # min > max
                    "max_lat": 49.9,
                    "min_lon": 14.0,
                    "max_lon": 14.8
                }
            },
            headers={"Authorization": f"Bearer {settings.API_KEY}"}
        )

        # Should be accepted (validation in service layer)
        assert response.status_code == 200 or response.status_code == 500

    def test_nonexistent_region(self, client, mock_redis):
        """Test querying non-existent region

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        with patch('api.api.analytics.AnalyticsService') as mock_service:
            mock_service.return_value.get_weekly_average_by_region = AsyncMock(
                return_value={
                    'weekly_average': 0.0,
                    'total_trips': 0,
                    'weeks_analyzed': 0
                }
            )

            response = client.post(
                "/analytics/weekly-trips",
                json={"region": "NonexistentCity"},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

        assert response.status_code == 200
        data = response.json()
        assert data["weekly_average"] == 0.0
        assert data["total_trips"] == 0