from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..models.job_models import JOB_TYPE_EVALUATION, JOB_TYPE_EXTEND_QUESTIONS, JobStatusResponse
from ..persistence.evaluation_repo import fail_unfinished_runs_for_job
from ..persistence.job_repository import get_job, update_job
from ..core.auth_utils import get_current_user
from ..models.sql_models import User
from ..db import get_db
from ..services.archive.draft_service import fail_extension_job

router = APIRouter(prefix="/jobs")


@router.get("/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = get_job(db, job_id)

    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    # batch_retrying mitsenden, damit das Frontend den Retry-Indikator in der Statusleiste anzeigen kann.
    return JobStatusResponse(
        job_id=job.id,
        job_type=job.job_type,
        status=job.status,
        progress=job.progress,
        batch_current=job.batch_current,
        batch_total=job.batch_total,
        batch_retrying=job.batch_retrying,
        stage_label=job.stage_label,
        result_data=job.result_data,
        error_message=job.error_message,
    )


@router.delete("/{job_id}", response_model=JobStatusResponse)
def cancel_job(
    job_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = get_job(db, job_id)

    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    if job.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    if job.status in {"completed", "failed"}:
        return JobStatusResponse(
            job_id=job.id,
            job_type=job.job_type,
            status=job.status,
            batch_current=job.batch_current,
            batch_total=job.batch_total,
            batch_retrying=job.batch_retrying,
            progress=job.progress,
            stage_label=job.stage_label,
            result_data=job.result_data,
            error_message=job.error_message,
        )

    cancellation = dict(
        stage_label="Generierung abgebrochen",
        error_message="Generierung wurde vom Nutzer abgebrochen.",
    )

    if job.job_type == JOB_TYPE_EXTEND_QUESTIONS:
        request_id = UUID(job.request_data["existing_request_id"])
        updated_job = fail_extension_job(db, request_id, current_user.id, job.id, **cancellation)
    else:
        updated_job = update_job(db, job.id, status="failed", **cancellation)
        if job.job_type == JOB_TYPE_EVALUATION:
            # Testlauf sofort als abgebrochen zeigen, auch wenn das Modell gerade noch antwortet.
            fail_unfinished_runs_for_job(db, job.id)

    if not updated_job:
        raise HTTPException(status_code=404, detail="Job not found.")

    return JobStatusResponse(
        job_id=updated_job.id,
        job_type=updated_job.job_type,
        status=updated_job.status,
        progress=updated_job.progress,
        batch_current=updated_job.batch_current,
        batch_total=updated_job.batch_total,
        batch_retrying=updated_job.batch_retrying,
        stage_label=updated_job.stage_label,
        result_data=updated_job.result_data,
        error_message=updated_job.error_message,
    )