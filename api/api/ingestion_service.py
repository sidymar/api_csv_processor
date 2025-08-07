import pandas as pd
import numpy as np
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import text
import json
import logging
import asyncio
from typing import Optional, Tuple
import geohash2

from api.models.trip import Trip
from api.models.ingestion_job import IngestionJob
from api.core.redis import RedisManager

logger = logging.getLogger(__name__)

class IngestionService:
    def __init__(self, db: Session, redis_manager: RedisManager):
        self.db = db
        self.redis_manager = redis_manager

    async def process_file(self, job_id: str, file_content: bytes, filename: str, chunk_size: int = 10000):
        """
        Process a CSV file for ingestion.

        Args:
            job_id (str): The ID of the ingestion job.
            file_content (bytes): The content of the CSV file.
            filename (str): The name of the CSV file.
            chunk_size (int): The size of the chunks to process.
        """

        try:
            # Update job status
            await self._update_job_status(job_id, "processing", "Reading and validating file")

            # Parse CSV content
            try:
                df = pd.read_csv(pd.io.common.BytesIO(file_content))
                total_rows = len(df)

                # Create job record
                job = IngestionJob(
                    id=job_id,
                    filename=filename,
                    status="processing",
                    total_rows=total_rows,
                    chunk_size=chunk_size,
                    started_at=datetime.utcnow()
                )
                self.db.add(job)
                self.db.commit()

            except Exception as e:
                await self._update_job_status(job_id, "failed", f"Failed to parse CSV: {str(e)}")
                return

            # Validate required columns
            required_columns = ['region', 'origin_coord', 'destination_coord', 'datetime', 'datasource']
            missing_columns = [col for col in required_columns if col not in df.columns]

            if missing_columns:
                error_msg = f"Missing required columns: {missing_columns}"
                await self._update_job_status(job_id, "failed", error_msg)

                job.status = 'failed'
                job.error_message = error_msg
                job.completed_at = datetime.utcnow()
                self.db.commit()
                return

            # Process data in chunks
            processed_rows = 0
            successful_rows = 0
            failed_rows = 0

            for chunk_start in range(0, total_rows, chunk_size):
                chunk_end = min(chunk_start + chunk_size, total_rows)
                chunk_df = df.iloc[chunk_start:chunk_end].copy()

                # Process chunk
                chunk_success, chunk_failed = await self._process_chunk(chunk_df, job_id)

                processed_rows += len(chunk_df)
                successful_rows += chunk_success
                failed_rows += chunk_failed

                # Update progress
                progress = (processed_rows / total_rows) * 100
                await self._update_job_status(
                    job_id,
                    "processing",
                    f"Processed {processed_rows}/{total_rows} rows ({progress:.1f}%)",
                    {
                        'processed_rows': processed_rows,
                        'successful_rows': successful_rows,
                        'failed_rows': failed_rows,
                        'progress_percent': progress
                    }
                )

                # Update database job record
                job.processed_rows = processed_rows
                job.successful_rows = successful_rows
                job.failed_rows = failed_rows
                self.db.commit()

                # Small delay to prevent overwhelming the system
                await asyncio.sleep(0.1)

            # Post-processing: Update aggregated tables
            await self._update_aggregations(job_id)

            # Mark job as completed
            job.status = 'completed'
            job.completed_at = datetime.utcnow()
            self.db.commit()

            await self._update_job_status(
                job_id,
                "completed",
                f"Successfully processed {successful_rows} trips. Failed: {failed_rows}",
                {
                    'total_rows': total_rows,
                    'successful_rows': successful_rows,
                    'failed_rows': failed_rows,
                    'progress_percent': 100.0
                }
            )

        except Exception as e:
            logger.error(f"Error processing file for job {job_id}: {str(e)}")
            await self._update_job_status(job_id, "failed", f"Processing error: {str(e)}")

            # Update database
            job = self.db.query(IngestionJob).filter_by(id=job_id).first()
            if job:
                job.status = 'failed'
                job.error_message = str(e)
                job.completed_at = datetime.utcnow()
                self.db.commit()

    async def _process_chunk(self, chunk_df: pd.DataFrame, job_id: str) -> Tuple[int, int]:
        """Process a single chunk of data


        Args:
            chunk_df (pd.DataFrame): The chunk of data to process.
            job_id (str): The ID of the ingestion job.

        Returns:
            Tuple[int, int]: A tuple containing the number of successful and failed rows.
        """
        successful_count = 0
        failed_count = 0
        trips_to_add = []

        for idx, row in chunk_df.iterrows():
            try:
                # Parse coordinates
                origin_coords = self._parse_coordinates(row['origin_coord'])
                dest_coords = self._parse_coordinates(row['destination_coord'])

                if not origin_coords or not dest_coords:
                    failed_count += 1
                    continue

                # Parse datetime
                try:
                    trip_datetime = pd.to_datetime(row['datetime'])
                except:
                    failed_count += 1
                    continue

                # Create trip record
                trip = Trip(
                    region=str(row['region']).strip(),
                    origin_coord_lat=origin_coords[0],
                    origin_coord_lon=origin_coords[1],
                    destination_coord_lat=dest_coords[0],
                    destination_coord_lon=dest_coords[1],
                    datetime=trip_datetime,
                    datasource=str(row['datasource']).strip(),
                    hour_of_day=trip_datetime.hour,
                    day_of_week=trip_datetime.weekday(),
                    week_number=trip_datetime.isocalendar()[1],
                    year=trip_datetime.year,
                    origin_geohash=geohash2.encode(origin_coords[0], origin_coords[1], precision=8),
                    destination_geohash=geohash2.encode(dest_coords[0], dest_coords[1], precision=8)
                )

                trips_to_add.append(trip)
                successful_count += 1

            except Exception as e:
                logger.warning(f"Failed to process row {idx} in job {job_id}: {str(e)}")
                failed_count += 1

        # Bulk insert trips
        if trips_to_add:
            self.db.add_all(trips_to_add)
            self.db.commit()

        return successful_count, failed_count

    def _parse_coordinates(self, coord_string: str) -> Optional[Tuple[float, float]]:
        """Parse coordinate string like 'POINT (lat lon)'

        Args:
            coord_string (str): The coordinate string to parse.

        Returns:
            Optional[Tuple[float, float]]: A tuple containing the latitude and longitude, or None if parsing fails.
        """
        try:
            coord_string = str(coord_string).strip()

            if coord_string.startswith('POINT'):
                # Format: 'POINT (lat lon)'
                coords = coord_string.replace('POINT (', '').replace(')', '').strip()
                lat, lon = map(float, coords.split())
                return (lat, lon)
            elif ',' in coord_string:
                # Format: 'lat,lon'
                lat, lon = map(float, coord_string.split(','))
                return (lat, lon)
            else:
                # Format: 'lat lon'
                lat, lon = map(float, coord_string.split())
                return (lat, lon)

        except Exception as e:
            logger.warning(f"Failed to parse coordinates '{coord_string}': {str(e)}")
            return None

    async def _update_aggregations(self, job_id: str):
        """Update aggregated tables after ingestion

        Args:
            job_id (str): The ID of the ingestion job.
        """
        try:
            await self._update_job_status(job_id, "processing", "Updating aggregations...")

            # Update trip groups
            await self._update_trip_groups()

            # Update weekly summaries
            await self._update_weekly_summaries()

            # Update regions
            await self._update_regions()

            # Update datasources
            await self._update_datasources()

        except Exception as e:
            logger.error(f"Error updating aggregations for job {job_id}: {str(e)}")

    async def _update_trip_groups(self):
        """Update trip groups table with new data

        Args:
            self (IngestionService): The ingestion service instance.
        """
        query = text("""
        INSERT INTO trip_groups (
            region, origin_lat_rounded, origin_lon_rounded,
            dest_lat_rounded, dest_lon_rounded, hour_group,
            trip_count, first_seen, created_at, updated_at
        )
        SELECT
            region,
            ROUND(origin_coord_lat::numeric, 3) as origin_lat_rounded,
            ROUND(origin_coord_lon::numeric, 3) as origin_lon_rounded,
            ROUND(destination_coord_lat::numeric, 3) as dest_lat_rounded,
            ROUND(destination_coord_lon::numeric, 3) as dest_lon_rounded,
            CASE
                WHEN hour_of_day BETWEEN 0 AND 5 THEN 0
                WHEN hour_of_day BETWEEN 6 AND 11 THEN 1
                WHEN hour_of_day BETWEEN 12 AND 17 THEN 2
                ELSE 3
            END as hour_group,
            COUNT(*) as trip_count,
            MIN(datetime) as first_seen,
            NOW() as created_at,
            NOW() as updated_at
        FROM trips t
        WHERE NOT EXISTS (
            SELECT 1 FROM trip_groups tg
            WHERE tg.region = t.region
                AND tg.origin_lat_rounded = ROUND(t.origin_coord_lat::numeric, 3)
                AND tg.origin_lon_rounded = ROUND(t.origin_coord_lon::numeric, 3)
                AND tg.dest_lat_rounded = ROUND(t.destination_coord_lat::numeric, 3)
                AND tg.dest_lon_rounded = ROUND(t.destination_coord_lon::numeric, 3)
                AND tg.hour_group = CASE
                    WHEN t.hour_of_day BETWEEN 0 AND 5 THEN 0
                    WHEN t.hour_of_day BETWEEN 6 AND 11 THEN 1
                    WHEN t.hour_of_day BETWEEN 12 AND 17 THEN 2
                    ELSE 3
                END
        )
        GROUP BY region, origin_lat_rounded, origin_lon_rounded,
                 dest_lat_rounded, dest_lon_rounded, hour_group
        ON CONFLICT (region, origin_lat_rounded, origin_lon_rounded, dest_lat_rounded, dest_lon_rounded, hour_group)
        DO UPDATE SET
            trip_count = trip_groups.trip_count + EXCLUDED.trip_count,
            updated_at = NOW()
        """)

        self.db.execute(query)
        self.db.commit()

    async def _update_weekly_summaries(self):
        """Update weekly trip summaries

        Args:
            self (IngestionService): The ingestion service instance.
        """
        query = text("""
        INSERT INTO weekly_trip_summaries (
            region, year, week_number, total_trips,
            unique_origins, unique_destinations,
            morning_trips, afternoon_trips, evening_trips, night_trips,
            min_lat, max_lat, min_lon, max_lon,
            created_at, updated_at
        )
        SELECT
            region, year, week_number,
            COUNT(*) as total_trips,
            COUNT(DISTINCT CONCAT(origin_coord_lat, ',', origin_coord_lon)) as unique_origins,
            COUNT(DISTINCT CONCAT(destination_coord_lat, ',', destination_coord_lon)) as unique_destinations,
            SUM(CASE WHEN hour_of_day BETWEEN 6 AND 11 THEN 1 ELSE 0 END) as morning_trips,
            SUM(CASE WHEN hour_of_day BETWEEN 12 AND 17 THEN 1 ELSE 0 END) as afternoon_trips,
            SUM(CASE WHEN hour_of_day BETWEEN 18 AND 23 THEN 1 ELSE 0 END) as evening_trips,
            SUM(CASE WHEN hour_of_day BETWEEN 0 AND 5 THEN 1 ELSE 0 END) as night_trips,
            MIN(LEAST(origin_coord_lat, destination_coord_lat)) as min_lat,
            MAX(GREATEST(origin_coord_lat, destination_coord_lat)) as max_lat,
            MIN(LEAST(origin_coord_lon, destination_coord_lon)) as min_lon,
            MAX(GREATEST(origin_coord_lon, destination_coord_lon)) as max_lon,
            NOW() as created_at,
            NOW() as updated_at
        FROM trips t
        WHERE NOT EXISTS (
            SELECT 1 FROM weekly_trip_summaries wts
            WHERE wts.region = t.region
                AND wts.year = t.year
                AND wts.week_number = t.week_number
        )
        GROUP BY region, year, week_number
        ON CONFLICT (region, year, week_number)
        DO UPDATE SET
            total_trips = weekly_trip_summaries.total_trips + EXCLUDED.total_trips,
            morning_trips = weekly_trip_summaries.morning_trips + EXCLUDED.morning_trips,
            afternoon_trips = weekly_trip_summaries.afternoon_trips + EXCLUDED.afternoon_trips,
            evening_trips = weekly_trip_summaries.evening_trips + EXCLUDED.evening_trips,
            night_trips = weekly_trip_summaries.night_trips + EXCLUDED.night_trips,
            updated_at = NOW()
        """)

        self.db.execute(query)
        self.db.commit()

    async def _update_regions(self):
        """Update regions table with statistics

        Args:
            self (IngestionService): The ingestion service instance.
        """
        query = text("""
        INSERT INTO regions (name, total_trips, first_trip_date, last_trip_date, created_at, updated_at)
        SELECT
            region as name,
            COUNT(*) as total_trips,
            MIN(datetime) as first_trip_date,
            MAX(datetime) as last_trip_date,
            NOW() as created_at,
            NOW() as updated_at
        FROM trips t
        WHERE NOT EXISTS (SELECT 1 FROM regions r WHERE r.name = t.region)
        GROUP BY region
        ON CONFLICT (name) DO UPDATE SET
            total_trips = (
                SELECT COUNT(*) FROM trips WHERE region = EXCLUDED.name
            ),
            last_trip_date = (
                SELECT MAX(datetime) FROM trips WHERE region = EXCLUDED.name
            ),
            updated_at = NOW()
        """)

        self.db.execute(query)
        self.db.commit()

    async def _update_datasources(self):
        """Update datasources table

        Args:
            self (IngestionService): The ingestion service instance.
        """
        query = text("""
        INSERT INTO datasources (name, region, total_trips, first_appearance, last_appearance, created_at, updated_at)
        SELECT
            datasource as name,
            region,
            COUNT(*) as total_trips,
            MIN(datetime) as first_appearance,
            MAX(datetime) as last_appearance,
            NOW() as created_at,
            NOW() as updated_at
        FROM trips t
        WHERE NOT EXISTS (
            SELECT 1 FROM datasources d
            WHERE d.name = t.datasource AND d.region = t.region
        )
        GROUP BY datasource, region
        ON CONFLICT (name, region) DO UPDATE SET
            total_trips = (
                SELECT COUNT(*) FROM trips
                WHERE datasource = EXCLUDED.name AND region = EXCLUDED.region
            ),
            last_appearance = (
                SELECT MAX(datetime) FROM trips
                WHERE datasource = EXCLUDED.name AND region = EXCLUDED.region
            ),
            updated_at = NOW()
        """)

        self.db.execute(query)
        self.db.commit()

    async def _update_job_status(self, job_id: str, status: str, message: str, extra_data: dict = {}):
        """Update job status in Redis for real-time monitoring

        Args:
            job_id (str): The ID of the ingestion job.
            status (str): The status of the ingestion job.
            message (str): The message to update the job status with.
            extra_data (dict, optional): Additional data to include in the job status.
        """
        status_data = {
            'job_id': job_id,
            'status': status,
            'message': message,
            'timestamp': datetime.utcnow()
        }

        if extra_data:
            status_data |= extra_data

        # Convert datetime to ISO format for JSON serialization
        status_data['timestamp'] = status_data['timestamp'].isoformat()

        # Store in Redis and publish update
        await self.redis_manager.set_job_status(job_id, status_data)
        await self.redis_manager.publish_job_update(job_id, status_data)