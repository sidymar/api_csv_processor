import pytest
import time
from io import BytesIO
from unittest.mock import patch, AsyncMock


from api.config import settings

class TestIngestionAPI:
    """Test cases for ingestion endpoints

    Args:
        client (TestClient): The test client.
        sample_csv_content (bytes): The sample CSV content.
        mock_redis (AsyncMock): The mock Redis manager.
    """

    def test_ingest_csv_success(self, client, sample_csv_content, mock_redis):
        """Test successful CSV file ingestion

        Args:
            client (TestClient): The test client.
            sample_csv_content (bytes): The sample CSV content.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        # Mock the background task
        with patch('api.api.ingestion.IngestionService') as mock_service:
            # Mock the service to simulate successful ingestion
            async def mock_process_file(job_id, content, filename, chunk_size):
                # Simulate successful processing
                pass

            mock_service.return_value.process_file = mock_process_file

            response = client.post(
                "/ingest/",
                files={"file": ("test.csv", BytesIO(sample_csv_content), "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

        # Should still accept the file (validation happens in background)
        assert response.status_code == 200

    def test_empty_csv_file(self, client):
        """Test handling of empty CSV file

        Args:
            client (TestClient): The test client.
        """

        empty_csv = b""

        with patch('api.api.ingestion.IngestionService'):
            response = client.post(
                "/ingest/",
                files={"file": ("empty.csv", BytesIO(empty_csv), "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

        assert response.status_code == 200  # Accepted but will fail in processing

    def test_malformed_csv(self, client):
        """Test handling of malformed CSV

        Args:
            client (TestClient): The test client.
        """

        malformed_csv = b"region,origin_coord,destination_coord,datetime,datasource\nPrague,POINT (50.0755"

        with patch('api.api.ingestion.IngestionService'):
            response = client.post(
                "/ingest/",
                files={"file": ("malformed.csv", BytesIO(malformed_csv), "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

        assert response.status_code == 200  # Accepted but will fail in processing


class TestIngestionPerformance:
    """Test ingestion performance and scalability

    Args:
        db_session (Session): The database session.
        mock_redis (AsyncMock): The mock Redis manager.
    """

    @pytest.mark.asyncio
    async def test_large_chunk_processing(self, db_session, mock_redis):
        """Test processing large chunks efficiently

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        from api.services.ingestion_service import IngestionService
        import pandas as pd

        service = IngestionService(db_session, mock_redis)

        # Create large dataset
        size = 1000
        data = {
            'region': ['Prague'] * size,
            'origin_coord': [f'POINT (50.{i:04d} 14.4378)' for i in range(size)],
            'destination_coord': [f'POINT (50.{i:04d} 14.4656)' for i in range(size)],
            'datetime': ['2024-01-15T10:30:00'] * size,
            'datasource': ['mobile_app'] * size
        }

        chunk_df = pd.DataFrame(data)

        # Process large chunk
        success_count, failed_count = await service._process_chunk(chunk_df, "test-job")

        assert success_count == size
        assert failed_count == 0

        # Verify all trips were created
        from api.models.trip import Trip
        trips = db_session.query(Trip).count()
        assert trips == size

    def test_concurrent_ingestion_jobs(self, client, sample_csv_content):
        """Test handling multiple concurrent ingestion jobs

        Args:
            client (TestClient): The test client.
            sample_csv_content (bytes): The sample CSV content.
        """

        with patch('api.api.ingestion.IngestionService'):
            responses = []

            # Submit multiple jobs concurrently
            for i in range(5):
                response = client.post(
                    "/ingest/",
                    files={"file": (f"test_{i}.csv", BytesIO(sample_csv_content), "text/csv")}
                )
                responses.append(response)

            # All should be accepted
            for response in responses:
                assert response.status_code == 200
                data = response.json()
                assert data["status"] == "started"

            # All should have unique job IDs
            job_ids = [r.json()["job_id"] for r in responses]
            assert len(set(job_ids)) == 5
            mock_service.return_value.process_file = AsyncMock()

            response = client.post(
                "/ingest/",
                files={"file": ("test.csv", BytesIO(sample_csv_content), "text/csv")}
            )

        assert response.status_code == 200
        data = response.json()

        assert "job_id" in data
        assert data["status"] == "started"
        assert "test.csv" in data["message"]
        assert "created_at" in data

    def test_ingest_invalid_file_type(self, client):
        """Test rejection of non-CSV files

        Args:
            client (TestClient): The test client.
        """

        response = client.post(
            "/ingest/",
            files={"file": ("test.txt", BytesIO(b"not a csv"), "text/plain")}
        )

        assert response.status_code == 400
        assert "Only CSV files are supported" in response.json()["detail"]

    def test_ingest_large_file(self, client, mock_redis):
        """Test handling of large files

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        # Create a large content
        large_content = b"region,origin_coord,destination_coord,datetime,datasource\n" * 100000

        with patch('api.api.ingestion.IngestionService'):
            response = client.post(
                "/ingest/",
                files={"file": ("large.csv", BytesIO(large_content), "text/csv")}
            )

        # Should still work (within 100MB limit)
        assert response.status_code == 200

    def test_get_job_status_success(self, client, mock_redis):
        """Test getting job status

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        job_id = "test-job-123"
        mock_status = {
            "job_id": job_id,
            "status": "processing",
            "progress_percent": 50.0,
            "total_rows": 1000,
            "processed_rows": 500,
            "successful_rows": 495,
            "failed_rows": 5,
            "message": "Processing...",
            "timestamp": "2024-01-15T10:30:00"
        }

        mock_redis.get_job_status.return_value = mock_status

        response = client.get(f"/ingest/{job_id}/status")

        assert response.status_code == 200
        data = response.json()
        assert data["job_id"] == job_id
        assert data["status"] == "processing"
        assert data["progress_percent"] == 50.0

    def test_get_job_status_not_found(self, client, mock_redis):
        """Test getting status for non-existent job

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        mock_redis.get_job_status.return_value = None

        response = client.get("/ingest/nonexistent-job/status")

        assert response.status_code == 404
        assert "Job not found" in response.json()["detail"]

    def test_stream_job_status(self, client, mock_redis):
        """Test streaming job status updates

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        job_id = "test-job-123"

        # Mock the stream of updates
        async def mock_stream():
            yield {"status": "processing", "progress_percent": 25.0}
            yield {"status": "processing", "progress_percent": 50.0}
            yield {"status": "completed", "progress_percent": 100.0}

        mock_redis.get_job_status.return_value = {
            "job_id": job_id,
            "status": "started"
        }
        mock_redis.subscribe_to_job_updates.return_value = mock_stream()

        response = client.get(f"/ingest/{job_id}/stream")

        assert response.status_code == 200
        assert response.headers["content-type"] == "text/event-stream; charset=utf-8"

    def test_list_ingestion_jobs(self, client, sample_ingestion_job):
        """Test listing ingestion jobs

        Args:
            client (TestClient): The test client.
            sample_ingestion_job (IngestionJob): The sample ingestion job.
        """

        response = client.get("/ingest/jobs")

        assert response.status_code == 200
        data = response.json()

        assert "jobs" in data
        assert len(data["jobs"]) == 1
        assert data["jobs"][0]["id"] == "test-job-123"
        assert data["jobs"][0]["status"] == "completed"
        assert data["total"] == 1

    def test_list_jobs_with_filters(self, client, sample_ingestion_job):
        """Test listing jobs with status filter

        Args:
            client (TestClient): The test client.
            sample_ingestion_job (IngestionJob): The sample ingestion job.
        """

        response = client.get("/ingest/jobs?status=completed&limit=10")

        assert response.status_code == 200
        data = response.json()
        assert len(data["jobs"]) == 1
        assert data["jobs"][0]["status"] == "completed"

    def test_cancel_ingestion_job(self, client, mock_redis):
        """Test canceling an ingestion job

        Args:
            client (TestClient): The test client.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        from api.models.ingestion_job import IngestionJob
        from datetime import datetime

        # Create a processing job
        job = IngestionJob(
            id="processing-job-123",
            filename="test.csv",
            status="processing",
            total_rows=1000,
            processed_rows=500,
            started_at=datetime.utcnow()
        )

        with patch('api.api.ingestion.Session') as mock_session:
            mock_db = mock_session.return_value
            mock_db.query.return_value.filter.return_value.first.return_value = job

            response = client.delete("/ingest/processing-job-123")

        assert response.status_code == 200
        assert "cancelled successfully" in response.json()["message"]

    def test_cancel_completed_job(self, client, sample_ingestion_job):
        """Test that completed jobs cannot be cancelled

        Args:
            client (TestClient): The test client.
            sample_ingestion_job (IngestionJob): The sample ingestion job.
        """

        response = client.delete("/ingest/test-job-123")

        assert response.status_code == 400
        assert "Cannot cancel completed" in response.json()["detail"]

    def test_cancel_nonexistent_job(self, client):
        """Test canceling non-existent job"""

        response = client.delete("/ingest/nonexistent-job")

        assert response.status_code == 404
        assert "Job not found" in response.json()["detail"]


class TestIngestionService:
    """Test cases for the IngestionService"""

    @pytest.mark.asyncio
    async def test_parse_coordinates_point_format(self):
        """Test parsing POINT format coordinates

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        from api.services.ingestion_service import IngestionService

        service = IngestionService(None, None)

        # Test POINT format
        coords = service._parse_coordinates("POINT (50.0755 14.4378)")
        assert coords == (50.0755, 14.4378)

        # Test comma-separated format
        coords = service._parse_coordinates("50.0755,14.4378")
        assert coords == (50.0755, 14.4378)

        # Test space-separated format
        coords = service._parse_coordinates("50.0755 14.4378")
        assert coords == (50.0755, 14.4378)

    @pytest.mark.asyncio
    async def test_parse_coordinates_invalid(self):
        """Test parsing invalid coordinates

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        from api.services.ingestion_service import IngestionService

        service = IngestionService(None, None)

        # Test invalid format
        coords = service._parse_coordinates("invalid coordinates")
        assert coords is None

        # Test empty string
        coords = service._parse_coordinates("")
        assert coords is None

    @pytest.mark.asyncio
    async def test_process_chunk_success(self, db_session, mock_redis):
        """Test processing a chunk of data successfully

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        from api.services.ingestion_service import IngestionService
        import pandas as pd

        service = IngestionService(db_session, mock_redis)

        # Create test data
        data = {
            'region': ['Prague', 'Turin'],
            'origin_coord': ['POINT (50.0755 14.4378)', 'POINT (45.0703 7.6869)'],
            'destination_coord': ['POINT (50.0596 14.4656)', 'POINT (45.0599 7.6797)'],
            'datetime': ['2024-01-15T10:30:00', '2024-01-15T14:22:00'],
            'datasource': ['mobile_app', 'cheap_mobile']
        }

        chunk_df = pd.DataFrame(data)

        # Process chunk
        success_count, failed_count = await service._process_chunk(chunk_df, "test-job")

        assert success_count == 2
        assert failed_count == 0

        # Verify trips were created
        from api.models.trip import Trip
        trips = db_session.query(Trip).all()
        assert len(trips) == 2
        assert trips[0].region == "Prague"
        assert trips[1].region == "Turin"

    @pytest.mark.asyncio
    async def test_process_chunk_with_errors(self, db_session, mock_redis):
        """Test processing chunk with some invalid data

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        from api.services.ingestion_service import IngestionService
        import pandas as pd

        service = IngestionService(db_session, mock_redis)

        # Create test data with some invalid entries
        data = {
            'region': ['Prague', 'Turin', 'Madrid'],
            'origin_coord': ['POINT (50.0755 14.4378)', 'invalid coords', 'POINT (40.4168 -3.7038)'],
            'destination_coord': ['POINT (50.0596 14.4656)', 'POINT (45.0599 7.6797)', 'invalid coords'],
            'datetime': ['2024-01-15T10:30:00', '2024-01-15T14:22:00', 'invalid date'],
            'datasource': ['mobile_app', 'cheap_mobile', 'metro_madrid']
        }

        chunk_df = pd.DataFrame(data)

        # Process chunk
        success_count, failed_count = await service._process_chunk(chunk_df, "test-job")

        assert success_count == 1  # Only Prague should succeed
        assert failed_count == 2   # Turin and Madrid should fail

        # Verify only valid trip was created
        from api.models.trip import Trip
        trips = db_session.query(Trip).all()
        assert len(trips) == 1
        assert trips[0].region == "Prague"


class TestIngestionValidation:
    """Test data validation during ingestion

    Args:
        client (TestClient): The test client.
    """

    def test_csv_validation_missing_columns(self, client):
        """Test CSV with missing required columns

        Args:
            client (TestClient): The test client.
        """

        invalid_csv = b"region,origin_coord,datetime\nPrague,POINT (50.0755 14.4378),2024-01-15T10:30:00"

        with patch('api.api.ingestion.IngestionService') as mock_service:
            # Mock the service to return validation error
            mock_service.return_value.process_file.side_effect = ValueError("Missing required columns")

            response = client.post(
                "/ingest/",
                files={"file": ("test.csv", invalid_csv, "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

            assert response.status_code == 400
            assert "Missing required columns" in response.json()["detail"]

    def test_csv_validation_invalid_coordinates(self, client):
        """Test CSV with invalid coordinate format

        Args:
            client (TestClient): The test client.
        """

        invalid_csv = b"region,origin_coord,destination_coord,datetime,datasource\nPrague,invalid_coords,POINT (50.0596 14.4656),2024-01-15T10:30:00,mobile_app"

        with patch('api.api.ingestion.IngestionService') as mock_service:
            mock_service.return_value.process_file.side_effect = ValueError("Invalid coordinate format")

            response = client.post(
                "/ingest/",
                files={"file": ("test.csv", invalid_csv, "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

            assert response.status_code == 400
            assert "Invalid coordinate format" in response.json()["detail"]

    def test_csv_validation_invalid_datetime(self, client):
        """Test CSV with invalid datetime format

        Args:
            client (TestClient): The test client.
        """

        invalid_csv = b"region,origin_coord,destination_coord,datetime,datasource\nPrague,POINT (50.0755 14.4378),POINT (50.0596 14.4656),invalid_date,mobile_app"

        with patch('api.api.ingestion.IngestionService') as mock_service:
            mock_service.return_value.process_file.side_effect = ValueError("Invalid datetime format")

            response = client.post(
                "/ingest/",
                files={"file": ("test.csv", invalid_csv, "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

            assert response.status_code == 400
            assert "Invalid datetime format" in response.json()["detail"]

    def test_empty_csv_file(self, client):
        """Test uploading an empty CSV file

        Args:
            client (TestClient): The test client.
        """

        empty_csv = b""

        with patch('api.api.ingestion.IngestionService') as mock_service:
            mock_service.return_value.process_file.side_effect = ValueError("Empty file")

            response = client.post(
                "/ingest/",
                files={"file": ("empty.csv", empty_csv, "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

            assert response.status_code == 400
            assert "Empty file" in response.json()["detail"]

    def test_malformed_csv_file(self, client):
        """Test uploading a malformed CSV file

        Args:
            client (TestClient): The test client.
        """

        malformed_csv = b"region,origin_coord,destination_coord,datetime,datasource\nPrague,POINT (50.0755 14.4378"  # Missing closing parenthesis and incomplete row

        with patch('api.api.ingestion.IngestionService') as mock_service:
            mock_service.return_value.process_file.side_effect = ValueError("Malformed CSV")

            response = client.post(
                "/ingest/",
                files={"file": ("malformed.csv", malformed_csv, "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

            assert response.status_code == 400
            assert "Malformed CSV" in response.json()["detail"]


class TestIngestionPerformance:
    """Test ingestion performance and scalability

    Args:
        db_session (Session): The database session.
        mock_redis (AsyncMock): The mock Redis manager.
    """

    @pytest.mark.asyncio
    async def test_large_file_processing(self, db_session, mock_redis):
        """Test processing a large CSV file

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        from api.services.ingestion_service import IngestionService
        import pandas as pd

        service = IngestionService(db_session, mock_redis)

        # Create large dataset
        large_data = []
        for i in range(1000):  # 1000 records
            large_data.append({
                'region': f'Region_{i % 10}',
                'origin_coord': f'POINT ({50 + i/1000} {14 + i/1000})',
                'destination_coord': f'POINT ({50.1 + i/1000} {14.1 + i/1000})',
                'datetime': f'2024-01-{(i % 30) + 1:02d}T{(i % 24):02d}:{(i % 60):02d}:00',
                'datasource': f'datasource_{i % 5}'
            })

        large_df = pd.DataFrame(large_data)

        start_time = time.time()
        success_count, failed_count = await service._process_chunk(large_df, "performance-test")
        processing_time = time.time() - start_time

        # Verify performance metrics
        assert success_count > 0
        assert processing_time < 30  # Should process 1000 records in less than 30 seconds
        assert success_count + failed_count == 1000

        # Calculate throughput
        throughput = success_count / processing_time
        assert throughput > 10  # Should process at least 10 records per second

    @pytest.mark.asyncio
    async def test_concurrent_ingestion(self, db_session, mock_redis):
        """Test concurrent file processing

        Args:
            db_session (Session): The database session.
            mock_redis (AsyncMock): The mock Redis manager.
        """

        from api.services.ingestion_service import IngestionService
        import pandas as pd
        import asyncio

        service = IngestionService(db_session, mock_redis)

        # Create multiple small datasets
        datasets = []
        for batch in range(5):
            data = []
            for i in range(100):
                record_id = batch * 100 + i
                data.append({
                    'region': f'Region_{record_id % 10}',
                    'origin_coord': f'POINT ({50 + record_id/1000} {14 + record_id/1000})',
                    'destination_coord': f'POINT ({50.1 + record_id/1000} {14.1 + record_id/1000})',
                    'datetime': f'2024-01-{(record_id % 30) + 1:02d}T{(record_id % 24):02d}:{(record_id % 60):02d}:00',
                    'datasource': f'datasource_{record_id % 5}'
                })
            datasets.append(pd.DataFrame(data))

        # Process datasets concurrently
        start_time = time.time()
        tasks = [
            service._process_chunk(df, f"concurrent-test-{i}")
            for i, df in enumerate(datasets)
        ]

        results = await asyncio.gather(*tasks)
        processing_time = time.time() - start_time

        # Verify all batches processed successfully
        total_success = sum(result[0] for result in results)
        total_failed = sum(result[1] for result in results)

        assert total_success > 0
        assert processing_time < 60  # Should process 500 records concurrently in less than 60 seconds
        assert total_success + total_failed == 500


class TestIngestionIntegration:
    """Integration tests for the complete ingestion pipeline

    Args:
        client (TestClient): The test client.
    """

    def test_end_to_end_ingestion_flow(self, client):
        """Test complete ingestion flow from upload to status check

        Args:
            client (TestClient): The test client.
        """

        # Create valid CSV data
        valid_csv = b"region,origin_coord,destination_coord,datetime,datasource\nPrague,POINT (50.0755 14.4378),POINT (50.0596 14.4656),2024-01-15T10:30:00,mobile_app\nTurin,POINT (45.0703 7.6869),POINT (45.0599 7.6797),2024-01-15T14:22:00,cheap_mobile"

        with patch('api.api.ingestion.IngestionService') as mock_service:
            # Mock successful upload
            mock_service.return_value.process_file.return_value = "job-12345"

            # Test upload
            upload_response = client.post(
                "/ingest/",
                files={"file": ("trips.csv", valid_csv, "text/csv")},
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

            assert upload_response.status_code == 200
            job_data = upload_response.json()
            assert "job_id" in job_data
            job_id = job_data["job_id"]

            # Mock status check
            mock_service.return_value.get_job_status.return_value = {
                "job_id": job_id,
                "status": "completed",
                "progress": 100,
                "total_records": 2,
                "processed_records": 2,
                "failed_records": 0,
                "created_at": "2024-01-15T10:30:00",
                "completed_at": "2024-01-15T10:31:00"
            }

            # Test status check
            status_response = client.get(
                f"/ingest/{job_id}/status",
                headers={"Authorization": f"Bearer {settings.API_KEY}"}
            )

            assert status_response.status_code == 200
            status_data = status_response.json()
            assert status_data["status"] == "completed"
            assert status_data["processed_records"] == 2
            assert status_data["failed_records"] == 0

    def test_ingestion_with_authentication(self, client):
        """Test ingestion endpoints require proper authentication

        Args:
            client (TestClient): The test client.
        """

        valid_csv = b"region,origin_coord,destination_coord,datetime,datasource\nPrague,POINT (50.0755 14.4378),POINT (50.0596 14.4656),2024-01-15T10:30:00,mobile_app"

        # Test without authentication
        response = client.post(
            "/ingest/",
            files={"file": ("trips.csv", valid_csv, "text/csv")}
        )
        assert response.status_code == 403

        # Test with invalid authentication
        response = client.post(
            "/ingest/",
            files={"file": ("trips.csv", valid_csv, "text/csv")},
            headers={"Authorization": "Bearer invalid-token"}
        )
        assert response.status_code == 401

    def test_ingestion_rate_limiting(self, client):
        """Test rate limiting on ingestion endpoints

        Args:
            client (TestClient): The test client.
        """

        valid_csv = b"region,origin_coord,destination_coord,datetime,datasource\nPrague,POINT (50.0755 14.4378),POINT (50.0596 14.4656),2024-01-15T10:30:00,mobile_app"

        with patch('api.api.ingestion.IngestionService') as mock_service:
            mock_service.return_value.process_file.return_value = "job-12345"

            # Make multiple rapid requests
            responses = []
            for i in range(10):
                response = client.post(
                    "/ingest/",
                    files={"file": (f"trips_{i}.csv", valid_csv, "text/csv")},
                    headers={"Authorization": f"Bearer {settings.API_KEY}"}
                )
                responses.append(response.status_code)

            # Should handle multiple requests gracefully
            success_count = sum(1 for status in responses if status == 200)
            assert success_count > 0  # At least some should succeed