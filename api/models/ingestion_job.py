# api/models/ingestion_job.py - Ingestion Job Model
from sqlalchemy import Column, String, Integer, DateTime, Text, Index
from api.models.base import BaseModel

class IngestionJob(BaseModel):
    """
    Track data ingestion jobs for monitoring and debugging
    """
    __tablename__ = "ingestion_jobs"

    id = Column(String(36), primary_key=True)  # UUID
    filename = Column(String(255))
    status = Column(String(20), nullable=False, default='started')  # started, processing, completed, failed

    # Progress tracking
    total_rows = Column(Integer, default=0)
    processed_rows = Column(Integer, default=0)
    successful_rows = Column(Integer, default=0)
    failed_rows = Column(Integer, default=0)

    # Timing
    started_at = Column(DateTime, nullable=False)
    completed_at = Column(DateTime)

    # Error handling
    error_message = Column(Text)
    error_details = Column(Text)  # JSON string with detailed error info

    # Metadata
    chunk_size = Column(Integer, default=10000)
    created_by = Column(String(100))  # User or system identifier

    __table_args__ = (
        Index('idx_job_status', 'status', 'started_at'),
    )

    @property
    def progress_percentage(self) -> float:
        """Calculate progress percentage"""
        if self.total_rows == 0:
            return 0.0
        return (self.processed_rows / self.total_rows) * 100

    @property
    def success_rate(self) -> float:
        """Calculate success rate"""
        if self.processed_rows == 0:
            return 0.0
        return (self.successful_rows / self.processed_rows) * 100