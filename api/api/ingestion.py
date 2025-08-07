from fastapi import APIRouter, HTTPException, BackgroundTasks, UploadFile, File, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from datetime import datetime
from typing import Optional

import uuid
import json

from api.core.database import get_db
from api.core.redis import get_redis, RedisManager
from api.core.security import (
    verify_api_key,
    validate_file_security,
    rate_limit_dependency,
    check_rate_limit,
    generate_secure_filename
)
from api.services.ingestion_service import IngestionService
from api.config import settings

router = APIRouter()

# Pydantic models
class IngestionJobResponse(BaseModel):
    job_id: str
    status: str
    created_at: datetime
    message: str

class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    progress_percent: float
    total_rows: int
    processed_rows: int
    successful_rows: int
    failed_rows: int
    message: str
    timestamp: datetime

@router.post("/", response_model=IngestionJobResponse)
async def ingest_data(
    background_tasks: BackgroundTasks,
    request: Request,
    file: UploadFile = File(...),
    chunk_size: int = settings.DEFAULT_CHUNK_SIZE,
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key),
    rate_limited: bool = Depends(rate_limit_dependency)
):
    """
    Ingest trip data from CSV file
    Processes data in chunks for scalability

    Requires authentication and is rate-limited for security.

    Args:
        background_tasks (BackgroundTasks): The background tasks.
        request (Request): The request.
        file (UploadFile): The file to ingest.
        chunk_size (int): The chunk size.
    """

    # Check upload rate limit (separate from general rate limit)
    client_ip = request.client.host
    if not check_rate_limit(f"upload_{client_ip}", settings.UPLOAD_RATE_LIMIT_PER_HOUR, 60):
        raise HTTPException(
            status_code=429,
            detail="Upload rate limit exceeded. Please try again later."
        )

    # Comprehensive file security validation
    validate_file_security(file)

    # Read and validate file content
    content = await file.read()
    file_size = len(content)

    # Generate secure filename for logging/tracking
    secure_filename = generate_secure_filename(file.filename)

    # Generate job ID
    job_id = str(uuid.uuid4())

    try:
        # Initialize ingestion service
        ingestion_service = IngestionService(db, redis_manager)

        # Start background ingestion process
        background_tasks.add_task(
            ingestion_service.process_file,
            job_id,
            content,
            secure_filename,  # Use secure filename
            chunk_size
        )

        return IngestionJobResponse(
            job_id=job_id,
            status="started",
            created_at=datetime.utcnow(),
            message=f"Ingestion job {job_id} started for file {secure_filename}"
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start ingestion: {str(e)}")

@router.get("/{job_id}/status", response_model=JobStatusResponse)
async def get_ingestion_status(
    job_id: str,
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
):
    """Get the current status of an ingestion job

    Args:
        job_id (str): The ID of the ingestion job.
        redis_manager (RedisManager): The Redis manager.
        authenticated (str): The API key.

    Returns:
        JobStatusResponse: The current status of the ingestion job.
    """

    try:
        status_data = await redis_manager.get_job_status(job_id)

        if not status_data:
            raise HTTPException(status_code=404, detail="Job not found")

        return JobStatusResponse(**status_data)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting job status: {str(e)}")

@router.get("/{job_id}/stream")
async def stream_ingestion_status(
    job_id: str,
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
):
    """
    Stream real-time updates for ingestion job status
    Server-Sent Events (SSE) implementation - no polling needed

    Args:
        job_id (str): The ID of the ingestion job.
        redis_manager (RedisManager): The Redis manager.
        authenticated (str): The API key.

    Returns:
        StreamingResponse: The streaming response.
    """

    async def event_stream():
        try:
            # First, send current status
            current_status = await redis_manager.get_job_status(job_id)
            if current_status:
                yield f"data: {json.dumps(current_status)}\n\n"

            # Then stream updates
            async for update in redis_manager.subscribe_to_job_updates(job_id):
                yield f"data: {json.dumps(update)}\n\n"

                # Stop streaming if job is completed or failed
                if update.get('status') in ['completed', 'failed']:
                    break

        except Exception as e:
            error_data = {"error": str(e), "timestamp": datetime.utcnow().isoformat()}
            yield f"data: {json.dumps(error_data)}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "Content-Type": "text/event-stream",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Cache-Control"
        }
    )

@router.get("/jobs")
async def list_ingestion_jobs(
    limit: int = 50,
    offset: int = 0,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    authenticated: str = Depends(verify_api_key)
):
    """List ingestion jobs with optional filtering

    Args:
        limit (int): The limit of jobs to return.
        offset (int): The offset of jobs to return.
        status (str): The status of the ingestion job.
    """

    from api.models.ingestion_job import IngestionJob

    try:
        query = db.query(IngestionJob)

        if status:
            query = query.filter(IngestionJob.status == status)

        jobs = query.order_by(IngestionJob.created_at.desc()).offset(offset).limit(limit).all()

        return {
            "jobs": [
                {
                    "id": job.id,
                    "filename": job.filename,
                    "status": job.status,
                    "progress_percent": job.progress_percentage,
                    "total_rows": job.total_rows,
                    "successful_rows": job.successful_rows,
                    "failed_rows": job.failed_rows,
                    "created_at": job.created_at.isoformat(),
                    "completed_at": job.completed_at.isoformat() if job.completed_at else None
                }
                for job in jobs
            ],
            "limit": limit,
            "offset": offset,
            "total": db.query(IngestionJob).count()
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error listing jobs: {str(e)}")

@router.delete("/{job_id}")
async def cancel_ingestion_job(
    job_id: str,
    db: Session = Depends(get_db),
    redis_manager: RedisManager = Depends(get_redis),
    authenticated: str = Depends(verify_api_key)
):
    """Cancel an ingestion job (if it's still running)

    Args:
        job_id (str): The ID of the ingestion job.
        db (Session): The database session.
        redis_manager (RedisManager): The Redis manager.
        authenticated (str): The API key.
    """

    from api.models.ingestion_job import IngestionJob

    try:
        # Get job from database
        job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()

        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        if job.status in ['completed', 'failed']:
            raise HTTPException(status_code=400, detail="Cannot cancel completed or failed job")

        # Update job status
        job.status = 'cancelled'
        job.completed_at = datetime.utcnow()
        db.commit()

        # Update Redis status
        cancel_data = {
            "job_id": job_id,
            "status": "cancelled",
            "message": "Job cancelled by user",
            "timestamp": datetime.utcnow().isoformat()
        }

        await redis_manager.set_job_status(job_id, cancel_data)
        await redis_manager.publish_job_update(job_id, cancel_data)

        return {"message": f"Job {job_id} cancelled successfully"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error cancelling job: {str(e)}")