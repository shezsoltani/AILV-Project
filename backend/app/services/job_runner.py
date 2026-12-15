from collections.abc import Callable
from uuid import UUID

from ..db import JobSessionLocal
from ..persistence.job_repository import get_job, lock_collection_for_extension_job, update_job
from ..models.generate_models import GenerateRequest
from ..models.slides_models import SlidesGenerateRequest
from .archive.draft_service import fail_extension_job
from .batch_runner import run_question_batches, run_slide_batches, JobCancelledError

def ensure_job_not_cancelled(db, job_id: UUID) -> None:
    job = get_job(db, job_id)
    if job and job.status == "failed" and job.error_message == "Generierung wurde vom Nutzer abgebrochen.":
        raise JobCancelledError()

async def run_questions_job(
    job_id: UUID,
    request_data: dict,
    user_id: UUID,
    *,
    session_factory: Callable = JobSessionLocal,
    question_batch_runner: Callable = run_question_batches,
) -> None:
    db = session_factory()
    existing_request_id = None

    def ensure_job_can_write() -> None:
        if existing_request_id is None:
            ensure_job_not_cancelled(db, job_id)
        elif not lock_collection_for_extension_job(db, existing_request_id, user_id, job_id):
            raise JobCancelledError()

    try:
        raw_request_id = request_data.get("existing_request_id")
        if raw_request_id is not None:
            existing_request_id = UUID(str(raw_request_id))
        ensure_job_can_write()
        update_job(db, job_id, status="running", progress=0, stage_label="Wird gestartet")

        def on_progress(progress: int, stage_label: str) -> None:
            ensure_job_can_write()
            update_job(db, job_id, progress=progress, stage_label=stage_label)

        req = GenerateRequest.model_validate(request_data.get("generation_request", request_data))
        batch_options = (
            {"existing_request_id": existing_request_id, "before_write": ensure_job_can_write}
            if existing_request_id is not None else {}
        )
        accumulated_questions, shared_request_id = await question_batch_runner(
            job_id=job_id,
            req=req,
            user_id=user_id,
            db=db,
            on_progress=on_progress,
            **batch_options,
        )
        ensure_job_can_write()

        update_job(
            db,
            job_id,
            status="completed",
            progress=100,
            stage_label="Abgeschlossen",
            result_data={
                "request_id": str(shared_request_id),
                "questions": accumulated_questions,
            },
        )

    except JobCancelledError:
        if existing_request_id is not None:
            db.rollback()
            fail_extension_job(db, existing_request_id, user_id, job_id,
                               error_message="Nachgenerierung wurde beendet.")
        return
    except Exception as e:
        if existing_request_id is not None:
            db.rollback()
            fail_extension_job(db, existing_request_id, user_id, job_id, error_message=str(e))
            return
        update_job(
            db,
            job_id,
            status="failed",
            error_message=str(e),
        )
    finally:
        db.close()

async def run_slides_job(
    job_id: UUID,
    request_data: dict,
    user_id: UUID,
    *,
    session_factory: Callable = JobSessionLocal,
    slide_batch_runner: Callable = run_slide_batches,
) -> None:
    db = session_factory()
    try:
        ensure_job_not_cancelled(db, job_id)
        update_job(db, job_id, status="running", progress=0, stage_label="Wird gestartet")

        def on_progress(progress: int, stage_label: str) -> None:
            ensure_job_not_cancelled(db, job_id)
            update_job(db, job_id, progress=progress, stage_label=stage_label)

        req = SlidesGenerateRequest(**request_data)
        accumulated_slides, shared_request_id = await slide_batch_runner(
            job_id=job_id,
            req=req,
            user_id=user_id,
            db=db,
            on_progress=on_progress,
        )
        ensure_job_not_cancelled(db, job_id)

        update_job(
            db,
            job_id,
            status="completed",
            progress=100,
            stage_label="Abgeschlossen",
            result_data={
                "request_id": str(shared_request_id),
                "slides": accumulated_slides,
            },
        )

    except JobCancelledError:
        return
    except Exception as e:
        db.rollback()
        update_job(
            db,
            job_id,
            status="failed",
            error_message=str(e),
        )
    finally:
        db.close()
