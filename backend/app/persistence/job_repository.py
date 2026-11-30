from datetime import timedelta
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models.job_models import JOB_TYPE_EXTEND_QUESTIONS
from ..models.sql_models import GenerationRequest, Job

EXTENSION_JOB_TIMEOUT = timedelta(minutes=15)
ACTIVE_JOB_STATUSES = ("pending", "running")


def _unfinished_extension_jobs(db: Session, request_id: UUID, user_id: UUID):
    return db.query(Job).filter(
        Job.user_id == user_id,
        Job.job_type == JOB_TYPE_EXTEND_QUESTIONS,
        Job.request_data["existing_request_id"].astext == str(request_id),
        Job.status.in_(ACTIVE_JOB_STATUSES),
    )


def find_active_extension_job(
    db: Session, request_id: UUID, user_id: UUID, *,
    lock: bool = False, include_expired: bool = False,
) -> Job | None:
    query = _unfinished_extension_jobs(db, request_id, user_id)
    if not include_expired:
        query = query.filter(Job.updated_at > func.clock_timestamp() - EXTENSION_JOB_TIMEOUT)
    if lock:
        query = query.with_for_update()
    return query.populate_existing().first()


def find_latest_extension_job(
    db: Session, request_id: UUID, user_id: UUID
) -> Job | None:
    return (
        db.query(Job)
        .filter(
            Job.user_id == user_id,
            Job.job_type == JOB_TYPE_EXTEND_QUESTIONS,
            Job.request_data["existing_request_id"].astext == str(request_id),
        )
        .order_by(Job.created_at.desc(), Job.id.desc())
        .first()
    )


def expire_extension_jobs(db: Session, request_id: UUID, user_id: UUID) -> None:
    _unfinished_extension_jobs(db, request_id, user_id).filter(
        Job.updated_at <= func.clock_timestamp() - EXTENSION_JOB_TIMEOUT
    ).update(
        {Job.status: "failed", Job.error_message: "Zeitlimit für die Nachgenerierung überschritten."},
        synchronize_session=False,
    )


def lock_question_collection(db: Session, request_id: UUID, user_id: UUID) -> bool:
    return (
        db.query(GenerationRequest.id)
        .filter(
            GenerationRequest.id == request_id,
            GenerationRequest.user_id == user_id,
            GenerationRequest.request_type == "questions",
        )
        .with_for_update()
        .first()
    ) is not None


def lock_collection_for_extension_job(
    db: Session, request_id: UUID, user_id: UUID, job_id: UUID
) -> bool:
    if not lock_question_collection(db, request_id, user_id):
        return False
    job = find_active_extension_job(db, request_id, user_id, lock=True)
    return job is not None and job.id == job_id

def create_job(
    db: Session,
    user_id: UUID,
    job_type: str,
    request_data: Optional[dict] = None,
) -> Job:
    job = Job(
        user_id=user_id,
        job_type=job_type,
        status="pending",
        progress=0,
        request_data=request_data,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def get_job(
    db: Session,
    job_id: UUID,
    *,
    lock: bool = False,
) -> Job | None:
    query = db.query(Job).filter(Job.id == job_id)
    if lock:
        query = query.with_for_update().populate_existing()
    return query.first()


def update_job(
    db: Session,
    job_id: UUID,
    status: Optional[str] = None,
    progress: Optional[int] = None,
    batch_current: Optional[int] = None,
    batch_total: Optional[int] = None,
    batch_retrying: Optional[bool] = None,
    stage_label: Optional[str] = None,
    result_data: Optional[Any] = None,
    error_message: Optional[str] = None,
) -> Job | None:
    job = get_job(db, job_id)
    if not job:
        return None

    if status is not None:
        job.status = status
    if progress is not None:
        job.progress = progress
    if batch_current is not None:
        job.batch_current = batch_current
    if batch_total is not None:
        job.batch_total = batch_total
    if batch_retrying is not None:
        job.batch_retrying = batch_retrying
    if stage_label is not None:
        job.stage_label = stage_label
    if result_data is not None:
        job.result_data = result_data
    if error_message is not None:
        job.error_message = error_message

    db.commit()
    db.refresh(job)
    return job
