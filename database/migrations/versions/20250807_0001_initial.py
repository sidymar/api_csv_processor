"""
Initial schema with partitions for trips and supporting tables.

Revision ID: 20250807_0001
Revises:
Create Date: 2025-08-07
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "20250807_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # trips parent table (range partition by year)
    conn.execute(sa.text(
        """
        CREATE TABLE IF NOT EXISTS trips (
            id SERIAL PRIMARY KEY,
            region VARCHAR(100) NOT NULL,
            origin_coord_lat DOUBLE PRECISION NOT NULL,
            origin_coord_lon DOUBLE PRECISION NOT NULL,
            destination_coord_lat DOUBLE PRECISION NOT NULL,
            destination_coord_lon DOUBLE PRECISION NOT NULL,
            datetime TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            datasource VARCHAR(100) NOT NULL,
            hour_of_day INTEGER NOT NULL,
            day_of_week INTEGER NOT NULL,
            week_number INTEGER NOT NULL,
            year INTEGER NOT NULL,
            origin_geohash VARCHAR(20),
            destination_geohash VARCHAR(20),
            created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW() NOT NULL
        ) PARTITION BY RANGE (year);
        """
    ))

    # Create a couple of recent partitions to demonstrate
    for yr in (2023, 2024, 2025):
        conn.execute(sa.text(
            f"""
            CREATE TABLE IF NOT EXISTS trips_{yr}
            PARTITION OF trips FOR VALUES FROM ({yr}) TO ({yr+1});
            """
        ))

    # Indexes on parent get propagated appropriately to partitions in PG13+
    conn.execute(sa.text(
        """
        CREATE INDEX IF NOT EXISTS idx_region_datetime ON trips (region, datetime);
        CREATE INDEX IF NOT EXISTS idx_origin_coords ON trips (origin_coord_lat, origin_coord_lon);
        CREATE INDEX IF NOT EXISTS idx_dest_coords ON trips (destination_coord_lat, destination_coord_lon);
        CREATE INDEX IF NOT EXISTS idx_time_grouping ON trips (hour_of_day, region);
        CREATE INDEX IF NOT EXISTS idx_weekly_analysis ON trips (region, year, week_number);
        CREATE INDEX IF NOT EXISTS idx_spatial_origin ON trips (origin_coord_lat, origin_coord_lon, region);
        CREATE INDEX IF NOT EXISTS idx_spatial_dest ON trips (destination_coord_lat, destination_coord_lon, region);
        """
    ))

    # ingestion_jobs
    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("filename", sa.String(length=255)),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="started"),
        sa.Column("total_rows", sa.Integer(), server_default="0"),
        sa.Column("processed_rows", sa.Integer(), server_default="0"),
        sa.Column("successful_rows", sa.Integer(), server_default="0"),
        sa.Column("failed_rows", sa.Integer(), server_default="0"),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime()),
        sa.Column("error_message", sa.Text()),
        sa.Column("error_details", sa.Text()),
        sa.Column("chunk_size", sa.Integer(), server_default="10000"),
        sa.Column("created_by", sa.String(length=100)),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Index("idx_job_status", "status", "started_at"),
    )

    # trip_groups
    op.create_table(
        "trip_groups",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("region", sa.String(length=100), nullable=False),
        sa.Column("origin_lat_rounded", sa.Float(), nullable=False),
        sa.Column("origin_lon_rounded", sa.Float(), nullable=False),
        sa.Column("dest_lat_rounded", sa.Float(), nullable=False),
        sa.Column("dest_lon_rounded", sa.Float(), nullable=False),
        sa.Column("hour_group", sa.Integer(), nullable=False),
        sa.Column("trip_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("avg_trip_duration", sa.Float()),
        sa.Column("first_seen", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Index("idx_trip_group_lookup", "region", "origin_lat_rounded", "origin_lon_rounded",
                 "dest_lat_rounded", "dest_lon_rounded", "hour_group", unique=True),
        sa.Index("idx_trip_count", "trip_count"),
    )

    # weekly_trip_summaries
    op.create_table(
        "weekly_trip_summaries",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("region", sa.String(length=100), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("week_number", sa.Integer(), nullable=False),
        sa.Column("total_trips", sa.Integer(), server_default="0", nullable=False),
        sa.Column("unique_origins", sa.Integer(), server_default="0"),
        sa.Column("unique_destinations", sa.Integer(), server_default="0"),
        sa.Column("morning_trips", sa.Integer(), server_default="0"),
        sa.Column("afternoon_trips", sa.Integer(), server_default="0"),
        sa.Column("evening_trips", sa.Integer(), server_default="0"),
        sa.Column("night_trips", sa.Integer(), server_default="0"),
        sa.Column("min_lat", sa.Float()),
        sa.Column("max_lat", sa.Float()),
        sa.Column("min_lon", sa.Float()),
        sa.Column("max_lon", sa.Float()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Index("idx_weekly_summary", "region", "year", "week_number", unique=True),
        sa.Index("idx_weekly_lookup", "region", "year", "week_number"),
    )

    # regions
    op.create_table(
        "regions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=100), nullable=False, unique=True),
        sa.Column("min_lat", sa.Float()),
        sa.Column("max_lat", sa.Float()),
        sa.Column("min_lon", sa.Float()),
        sa.Column("max_lon", sa.Float()),
        sa.Column("total_trips", sa.Integer(), server_default="0"),
        sa.Column("first_trip_date", sa.DateTime()),
        sa.Column("last_trip_date", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Index("ix_regions_name", "name", unique=True),
    )

    # datasources
    op.create_table(
        "datasources",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("region", sa.String(length=100), nullable=False),
        sa.Column("total_trips", sa.Integer(), server_default="0"),
        sa.Column("first_appearance", sa.DateTime(), nullable=False),
        sa.Column("last_appearance", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("NOW()"), nullable=True),
        sa.Index("idx_datasource_region", "name", "region", unique=True),
        sa.Index("idx_latest_datasource", "region", "last_appearance"),
    )


def downgrade() -> None:
    op.drop_table("datasources")
    op.drop_table("regions")
    op.drop_table("weekly_trip_summaries")
    op.drop_table("trip_groups")
    op.drop_table("ingestion_jobs")
    # Drop partitions then parent
    conn = op.get_bind()
    for yr in (2023, 2024, 2025):
        conn.execute(sa.text(f"DROP TABLE IF EXISTS trips_{yr} CASCADE;"))
    conn.execute(sa.text("DROP TABLE IF EXISTS trips CASCADE;"))

